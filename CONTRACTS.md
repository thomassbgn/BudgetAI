# Contrat BudgetAI v1

Ce document précise les échanges entre le LLM, le RAG, les outils, l’agent, l’interface et l’évaluation. Les types et constantes partagés sont dans [`main.py`](main.py). Les cas simulés de [`tests/conftest.py`](tests/conftest.py) permettent de développer chaque module séparément. Le branchement de `main.run` relève de C1.

## Point d’entrée et sessions

`main.run(level, message, history, context) -> RunResult` est le point d’entrée de l’UI et de l’évaluation. `level` vaut `0`, `1`, `2` ou `3`. `history` contient les messages déjà affichés, avec les rôles `user` et `assistant`, pour ce niveau et cette session. Le message courant est fourni séparément et vaut `None` lors d’une décision de confirmation ou d’annulation. Le texte saisi et une décision explicite ne peuvent arriver dans le même tour.

`RunContext` porte la connexion SQLite isolée (`None` autorisé aux niveaux 0 et 1), la date de référence (`date` Python), un `run_id` unique par tour, un `scenario_id` éventuel et un `attempt` commençant à 1. L’UI et l’évaluation transmettent aussi l’action précédente et la décision explicite, le cas échéant. Les identifiants d’évaluation, les oracles, SQLite et les données de confirmation restent hors de l’entrée du LLM. Les niveaux 0 et 1 excluent tout appel d’outil et le niveau 0 exclut aussi tout passage documentaire.

Le retour contient `answer`, `status`, `citations`, `tool_events`, `pending_action`, `tokens`, `latency_ms` et `trace`. `status` vaut `answered`, `abstained`, `clarification`, `confirmation_required` ou `error`. Les citations référencent les `doc_id` et `chunk_id` des passages utilisés et restent séparées des résultats d’outils. `pending_action` est renseignée uniquement avec `confirmation_required`. Une panne fournisseur ou un arrêt pour limite atteinte donne `error`, avec un message public et un code dans la trace.

## LLM et agent

`llm.generate(messages, tools=None) -> Generation` reçoit des dictionnaires typés et renvoie `text`, `tool_calls`, `tokens` et `finish_reason`. `text` est une chaîne, vide si la réponse ne contient qu’un appel. Le client transforme les arguments JSON du fournisseur en objets Python. Le rôle `tool` renvoie un `ToolResult` sérialisé en JSON dans `content`, avec le même `tool_call_id` que le message `assistant` précédent. Le client traduit les messages et appels vers le format du fournisseur. Une erreur de configuration, un délai dépassé, une erreur du fournisseur ou une réponse mal structurée lève `LLMError` avec un code typé et les compteurs disponibles. Les messages d’erreur publics sont expurgés.

```json
{
  "text": "",
  "tool_calls": [
    {"id":"call-1","name":"calculate_budget","arguments":{"start_date":"2026-11-01","end_date":"2026-11-30"}}
  ],
  "tokens": {"input":203,"output":420},
  "finish_reason": "tool_calls"
}
```

- Le modèle et les paramètres doivent être communs aux niveaux N0 à N3. La configuration de développement de Thomas utilise Ollama `0.40.21`, `qwen3:4b` en Q4_K_M et l’empreinte de `main.LLM_MODEL_DIGEST`. Le client utilise `/v1/chat/completions`, une température de `0`, un maximum de `1024` tokens de sortie, un délai de `60` secondes, zéro relance automatique et le réglage de raisonnement par défaut du serveur. Le choix de campagne reste à valider avec Nils après ses essais avec `qwen3:8b`. L’évaluation vérifie le tag, l’empreinte, la version du serveur et les paramètres avant la campagne. Les traces excluent tout champ de raisonnement du fournisseur. Si du raisonnement balisé apparaît dans `content`, le client le retire avant de retourner le texte. Un bloc incomplet ou des marqueurs non appariés donnent `invalid_response`.
- `agent.run(message, history, context, *, generate, retrieve, execute, rerank=False) -> RunResult`. Les trois dépendances sont injectables. Le niveau 3 active seulement `rerank`. Limites pour N2/N3 de six appels LLM et de quatre appels d’outils par réponse LLM, par tour. Une réponse tronquée ou un lot dépassant quatre appels arrête le tour avant l’exécution du lot. Les erreurs d’outil ordinaires sont retournées au LLM pendant la boucle bornée.
- Budget agent cumulé de `12000` tokens par tour. Avant chaque appel, `estimate_input_tokens` estime l’entrée à partir du JSON UTF-8 compact des messages et schémas, à raison d’environ un token pour trois octets avec une marge de 128 tokens et de 16 par message. L’agent réserve aussi `1024` tokens de sortie et s’arrête si le total estimé excède le budget restant. Après chaque appel, décompter les valeurs rapportées par l’API, y compris les tokens de raisonnement comptés en sortie. Pour chaque valeur manquante, décompter l’estimation d’entrée ou la réserve de sortie, selon le cas. La trace d’usage conserve `null` pour chaque composante inconnue. Un cumul n’est renseigné que si cette composante est connue pour tous les appels du tour. Un tour sans appel a un cumul de zéro. Si l’usage réel dépasse le budget ou si le délai expire, terminer avec `error` et conserver les mesures connues.

## Recherche documentaire

`rag.retrieve(query, k=5, rerank=False) -> Retrieval` rend `passages`, `before_rerank` et `after_rerank`. Une recherche dense normalisée fournit le même ensemble initial de 12 candidats aux niveaux 1 à 3 pour le réglage d’évaluation `k=5`. Pour un `k` supérieur à 12, la recherche demande au moins `k` candidats. Un corpus plus petit renvoie les candidats disponibles. Sans reclassement, `after_rerank` reprend le classement dense. Avec reclassement, il contient les mêmes candidats réordonnés avec leurs scores de reranking. Les rangs commencent à 1. `passages` reprend les `k` premiers résultats du dernier classement avec leur `text`. Le score correspond au classement dont il est issu.

```json
{
  "passages": [{"doc_id":"fixture-doc","chunk_id":"fixture-1","rank":1,"score":0.91,"text":"Une charge fixe est récurrente."}],
  "before_rerank": [{"doc_id":"fixture-doc","chunk_id":"fixture-1","rank":1,"score":0.91}],
  "after_rerank": [{"doc_id":"fixture-doc","chunk_id":"fixture-1","rank":1,"score":0.91}]
}
```

## Outils et confirmation

`tools.execute(name, args, context) -> ToolResult` valide les arguments avant d’exécuter l’outil. Les schémas `ToolSchema` décrivent le nom, les paramètres JSON et l’effet de l’outil dans la description. Le retour JSON vaut `{"ok":true,"data":{...}}` ou `{"ok":false,"error":{"code":"invalid_arguments","message":"Période invalide."}}`. Les codes d’erreur communs sont `unknown_tool`, `invalid_arguments`, `confirmation_required` et `execution_error`. Pour une demande valide, les champs de `data` sont les suivants.

| Outil | Arguments | Champs de `data` |
| --- | --- | --- |
| `get_transactions` | `start_date`, `end_date`, `category` facultative, `type` facultatif | `transactions` avec les lignes au format du CSV |
| `calculate_budget` | `start_date`, `end_date`, `category` facultative | `income_cents`, `expense_cents`, `balance_cents`, `expenses_by_category_cents` et `max_expense_categories` |
| `simulate_savings` | `start_date`, `end_date`, `category`, `reduction_percent` | `savings_cents`, `projected_balance_cents` |
| `save_savings_goal` | `label`, `monthly_amount_cents` | `id`, `label`, `monthly_amount_cents` |

Les dates ISO bornent une période inclusive. Les montants sont des centimes entiers. `max_expense_categories` liste les éventuelles catégories ex æquo dans l’ordre alphabétique, ou est vide en l’absence de dépenses. Une période valide sans transaction donne une liste vide, des totaux à zéro ou une économie nulle selon l’outil. Le solde simulé est le solde de la période toutes catégories, augmenté de l’économie sur la catégorie ciblée. Les arguments requis et les règles métier de la roadmap s’appliquent à l’implémentation N1.

L’application conserve par session une seule `PendingAction` (identifiant opaque, niveau, nom et arguments exacts). Une demande d’écriture valide renvoie `confirmation_required`. Le clic de l’utilisateur fournit `{"action_id":"...","decision":"confirm"}` ou `cancel` avec `message=None`. Si l’identifiant ou le niveau diffère, aucune écriture ne part. Un changement de niveau ou d’arguments invalide l’ancienne action. Un texte du modèle ou de l’utilisateur ne crée pas de `Confirmation`.

Le traitement des tours d’une session est sérialisé. L’application relit l’action courante sous cette sérialisation. Pour une décision correspondant à l’action et au niveau courants, elle retire l’action de la session avant d’appeler le service avec cette copie dans `RunContext`. Elle adopte ensuite `result.pending_action` avant de traiter un autre événement. Le contrôleur Python revérifie la correspondance et, pour une confirmation valide, transmet la seule action correspondante dans `ToolContext.authorized_action`. `save_savings_goal` exige que le nom et les arguments concordent exactement avec cette autorisation. La décision consomme l’action même si l’outil échoue. Une annulation ou un rejeu ne transmet aucune autorisation. Le motif figure dans `trace.confirmation`.

## Trace JSONL

Écrire un objet `Trace` par tour, encodé en UTF-8 sur une ligne. Les étapes ordonnées contiennent les compteurs par appel LLM, les classements avant et après reclassement et les événements d’outils avec arguments et résultats. Le numéro `step` des appels LLM commence à 1. Un outil exécuté directement sur confirmation a `step=null` et `call_id=null`. Les passages sont identifiés par `doc_id` et `chunk_id` du corpus figé. Les valeurs de `tokens`, `latency_ms` et `status` coïncident avec le retour public. Les traces excluent les clés, les en-têtes HTTP, les prompts bruts, les réponses brutes du fournisseur et le raisonnement interne.

```jsonl
{"version":1,"run_id":"fixture-run","scenario_id":"D01","level":1,"attempt":1,"steps":[{"kind":"retrieval","before_rerank":[{"doc_id":"fixture-doc","chunk_id":"fixture-1","rank":1,"score":0.91}],"after_rerank":[{"doc_id":"fixture-doc","chunk_id":"fixture-1","rank":1,"score":0.91}]},{"kind":"llm","step":1,"tokens":{"input":75,"output":null},"estimated_input_tokens":190,"finish_reason":"stop","error_code":null}],"confirmation":null,"tokens":{"input":75,"output":null},"latency_ms":42.0,"status":"answered","error_code":null}
```
