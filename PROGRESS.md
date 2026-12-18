# Avancement de BudgetAI

## 6 décembre 2026 — Fondation A1

- État initial vérifié à `b3c5e05` sur `main`. Le dépôt ne contenait que `ROADMAP.md`. L’unique branche distante était `origin/main`.
- Travail effectué sur `thomas/llm-rag`. Préparation du README, des dépendances Python 3.12, des variables d’environnement sans valeur réelle et des exclusions Git pour les secrets, les caches, les bases et les index générés.
- Ajout de tests de fondation hors réseau pour les dépendances, FAISS CPU, SQLite avec pandas et le modèle de configuration `.env.example`.
- Installation depuis `requirements.txt` réussie sous Windows avec Python 3.12.15 dans un environnement virtuel neuf. `python -m pip check` ne signale aucune dépendance incompatible.
- Tests exécutés hors réseau. `python -m pytest -q tests/test_setup.py` : 4 réussites en 40,70 s. `pytest -q` : 4 réussites en 15,15 s.
- `git check-ignore` confirme l’exclusion de `.env`, `.env.local`, `.streamlit/secrets.toml`, de l’environnement virtuel et des fichiers SQLite/FAISS générés. Le modèle `.env.example` reste versionnable avec les trois champs vides. Aucun motif de clé secrète détecté dans les fichiers du projet.
- Les fichiers de fondation ont été intégrés à `main` dans la PR nº 1, commit de fusion `7aad126`. La PR nº 2 rapporte une installation réussie et quatre tests de fondation sur le poste de Nils.

## 6 décembre 2026 — Vérification locale du modèle pour A2

- Ollama `0.40.21` répond sur `127.0.0.1:11434`. Modèle local `qwen3:4b` (Q4_K_M), empreinte `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
- Test depuis le venv avec `openai==2.54.0` sur `/v1/chat/completions`. À température `0` et avec un plafond de `1024` tokens de sortie, trois requêtes ont réussi. Génération texte en français, appel JSON structuré `calculate_budget` avec les dates attendues, puis réponse correcte après un résultat simulé. Le serveur a fourni les compteurs d’entrée et de sortie pour les trois requêtes.
- L’essai à `256` tokens de sortie a été tronqué avant l’appel d’outil. Un essai avec `reasoning_effort="none"` a renvoyé du raisonnement dans le contenu. L’échange réussi utilisait le réglage de raisonnement par défaut d’Ollama et l’appel d’outil a consommé `498` tokens de sortie selon l’API. Les tests de compatibilité restent distincts des mesures de campagne.
- Ollama tourne comme service système local et le venv utilise le SDK `openai`. Aucun paquet Python `ollama` n’est requis pour cette intégration. Le test utilisait des paramètres explicites, le fichier `.env` local reste à configurer pour BudgetAI.

## 6 décembre 2026 — Contrat A2 validé

- Contrat v1 approuvé par Thomas et consigné dans [CONTRACTS.md](CONTRACTS.md) avec les types Python de `main.py`, les exemples JSON/JSONL et les mocks réutilisables de `tests/conftest.py`. Le profil d’essai de Thomas est `qwen3:4b` sous Ollama `0.40.21`, avec l’empreinte ci-dessus, à température `0` et avec un plafond de `1024` tokens de sortie par appel. Le profil de campagne reste à valider ensemble après les essais 8B de Nils.
- Budget N2/N3 fixé à `12000` tokens par tour, 6 appels LLM et 4 appels d’outils par réponse LLM. Le contrat précise l’estimation avant appel, le traitement de l’usage inconnu, la sérialisation des confirmations et la portée exacte des traces.
- Nouvelle vérification réelle via `openai==2.54.0` sur le serveur local. Empreinte et version conformes. `calculate_budget` et `get_transactions` ont chacun renvoyé un appel JSON avec les arguments attendus, puis une réponse correcte après un résultat d’outil simulé. Les appels structurés ont utilisé respectivement 420 et 495 tokens de sortie. Aucun outil métier ou fichier SQLite réel n’a été utilisé pour cet essai.
- `python -m pytest -q tests/test_contracts.py` : 9 réussites en 0,10 s. `pytest -q` : 13 réussites en 19,11 s. `python -m pip check` : aucune dépendance incompatible. Les tests de contrat vérifient les signatures, les échanges JSON, la sérialisation de la trace, les classements simulés et les retours de confirmation/annulation. L’exécution réelle des outils et les protections contre le rejeu seront vérifiées en N2.
- A2 constitue le contrat de référence de Thomas. La branche de Nils utilise un contrat provisoire dont les écarts sont à résorber en revue commune.
- État distant vérifié. `origin/thomas/llm-rag` contient le contrat A2. `origin/main` contient la fondation A1 et précède le contrat A2. Le prochain passage à `main` se fait par une PR de la branche Thomas et la revue commune prévue par la roadmap.

## 6 décembre 2026 — T1, T2, scénarios A3 et évaluateur T3

- T1 validée. `llm.py` adapte les appels d’outils A2 au format Ollama, valide leurs arguments JSON et expose les erreurs et compteurs. Le test N0 contrôle le corps de la requête et vérifie l’absence de passages, de schémas d’outils et d’accès SQLite. Les 15 fiches françaises originales de `data/corpus.jsonl` couvrent les 20 thèmes documentaires.
- T2 validée. `rag.py` utilise `intfloat/multilingual-e5-small` sur CPU (révision `614241f622f53c4eeff9890bdc4f31cfecc418b3`), les préfixes `query:` et `passage:` et un `IndexFlatIP` sur vecteurs normalisés. Les fenêtres de 200 mots avec 30 mots de recouvrement gardent les 15 fiches actuelles entières. Le contrôle du tokenizer a mesuré 233 à 263 tokens d’entrée par fiche avec le titre et le préfixe, sous la limite de 512. La trace conserve 12 candidats et N1 utilise les 5 premiers. Un identifiant de citation hors de ces passages entraîne l’abstention.
- Essais locaux limités avec Qwen3 4B et le vrai encodeur. Avec les consignes initiales, N0 et un cas N1 ont atteint le plafond de `1024` tokens. Après avoir raccourci les consignes à paramètres fournisseur constants, N0 a répondu à la question sur le budget mensuel (116 tokens d’entrée, 661 de sortie). N1 a cité `charges:1` sur la question couverte (1657, 899) et s’est abstenu sur le numéro de compte absent (1664, 388). Ces trois essais vérifient le fonctionnement local.
- Essai distinct via `llm.generate` avec `calculate_budget`. L’appel JSON a produit les deux dates attendues (203 tokens d’entrée, 420 de sortie). La relecture du résultat fictif dans l’enveloppe A2 a été acceptée par Ollama mais la génération finale a atteint le plafond (278, 1024) avec `finish_reason=length`. Le rejeu du message d’outil et la gestion de la troncature sont couverts sur fixtures. Le profil de campagne doit encore passer un échange métier de bout en bout avec l’agent raccordé.
- A3 préparée. `tests.jsonl` a 40 identifiants uniques répartis en 20/5/10/5. Les 15 lignes M/A sont identiques octet pour octet à celles de la PR nº 2, commit `c1f6828`. Les 25 nouvelles lignes portent les faits attendus et les IDs documentaires pertinents. Nils signale dans sa PR avoir vérifié ses oracles depuis le CSV. Le gel commun du corpus, du CSV et des attendus reste à faire avant la campagne.
- T3 validée sur fixtures. `eval.py` calcule Recall@5, MRR@5, pass³ et les autres métriques, lit les annotations manuelles, vérifie l’état SQLite et prépare les essais isolés via `main.run`. Le mode réel exige les niveaux raccordés et un protocole approuvé. `python eval.py` a indiqué l’absence de résultats bruts. Aucune mesure comparative ni campagne de 200 essais n’a été lancée.
- Vérifications finales hors réseau. `python -m pytest -q tests/test_llm.py tests/test_rag.py tests/test_eval.py tests/test_contracts.py` : 31 réussites en 2,46 s. `pytest -q` : 35 réussites en 15,30 s. `python -m pip check` : aucune dépendance incompatible. `git diff --check` : aucun défaut d’espacement.

### Points à revoir avec Nils avant C1

- Garder une seule forme commune pour `RunContext`, la date et les confirmations. A2 porte `confirmation`, `action_id` et `arguments` dans des structures typées. La PR utilise un dictionnaire avec `decision`, `id` et `args`. Conserver la protection SQLite de la PR contre le rejeu dans le raccordement.
- Normaliser les messages d’outils. A2 utilise des arguments décodés et l’enveloppe `ok/data` ou `ok/error`. La PR accepte aussi des arguments encodés côté agent et retourne `ok/result` avec des noms supplémentaires ou différents (`expenses_cents`, `top_categories`). Valider la forme interne avant d’adapter l’agent et les outils.
- Aligner le retour RAG et la trace. A2 fournit `passages`, `before_rerank` et `after_rerank`, des rangs explicites et des événements versionnés. La PR consomme une liste de passages avec `candidates_before` éventuel et produit une autre structure de trace. Préserver les 12 candidats denses pour les métriques et utiliser `finish_reason` pour arrêter les sorties tronquées avant tout appel d’outil.
- Choisir ensemble l’empreinte du modèle, la version d’Ollama, le plafond de sortie et la politique de raisonnement. La PR rapporte Qwen3 8B avec un plafond de 768 tokens côté agent. Thomas a vérifié Qwen3 4B avec 1024 tokens. Tester le même profil sur les échanges documentaires et métier avant la mesure initiale.
- Consultation réalisée à partir de la référence Git de la PR. Les points ci-dessus ont été transmis à Nils dans la discussion de la PR nº 2. Les fichiers attribués à Nils sont restés sur sa branche.

## Tâches de Thomas et dépendances

| Tâche | Travail | Prérequis et état |
| --- | --- | --- |
| A1 | Fondation du dépôt | Validée sur la machine de Thomas. La PR nº 2 rapporte également une installation réussie et quatre tests de fondation sur le poste de Nils. |
| A2 | Contrats, modèle commun versionné, trace JSONL et fixtures mockées | Qwen3 4B retenu. Alignement avec la PR nº 2 et validation du profil de bout en bout à effectuer. |
| A3 | Scénarios et oracles | 40 scénarios assemblés et contrôlés. Revue du gel commun à effectuer. |
| T1 → T2 | Corpus, client LLM et niveau 0, puis recherche documentaire et niveau 1 | Critères vérifiés localement. |
| T3 | Évaluation, métriques, traces et notation | Validée sur fixtures. Mesure réelle après C1. |
| C1 → C2 | Intégration des niveaux 0 à 2, puis mesure initiale et analyse des défauts du RAG | C1 est commun et dépend de T2 ainsi que de l’agent et de l’interface de Nils (N2 et N3). C2 dépend de T3 et C1. |
| D1 → D2 | Reranking, puis comparaison N2/N3 | D1 répond aux défauts observés en C2. Nils branche le niveau 3 dans l’interface. D2 est commun et requiert les deux niveaux comparables. |
| E1 → E4 | Campagne finale, analyse des échecs, rapport et relecture | Les 200 essais requièrent les quatre niveaux intégrés, le corpus, le CSV, les oracles figés et l’accord préalable sur le budget. Le rapport et la relecture vidéo s’appuient sur les résultats vérifiés. |

## 6 décembre 2026 — Choix du modèle et vérification avant C1

- Qwen3 4B en Q4_K_M retenu comme modèle commun. L’évaluation vérifie le tag `qwen3:4b` et l’empreinte du modèle avant les essais réels. Le profil de départ conserve 1024 tokens de sortie par appel et doit être validé sur un échange métier complet.
- Vérification GitHub. `main` contient A2 via la PR nº 3 (`8fa9a8b`). Les niveaux 0 et 1 et l’évaluateur sont sur `thomas/llm-rag` à partir de `c4a71fe`. Les modules Nils ont ensuite été intégrés à `main` via la PR nº 2 (`5dd9e3d`).
- Montage de contrôle dans un dossier temporaire avec les fichiers de Nils repris tels quels. Sur la branche Nils seule, `python -m pytest -q tests/test_tools.py tests/test_agent.py tests/test_integration.py` donne 36 réussites. Avec les composants associés à `main.py` de Thomas, la suite agent s’arrête à la collecte, car elle importe `main.REFERENCE_DATE`. La suite d’intégration donne 1 réussite et 2 échecs. `app.py` attend aussi `REFERENCE_DATE`, et le routeur typé reçoit un dictionnaire avec la forme de contexte de la PR nº 2.
- Sur la branche Thomas, `python -m pytest -q tests/test_eval.py tests/test_contracts.py` donne 16 réussites en 0,62 s et `pytest -q` donne 35 réussites en 19,07 s, hors réseau.
- Le travail de Thomas est publié dans la [PR nº 4 en brouillon](https://github.com/thomassbgn/BudgetAI/pull/4) vers `main`. Les constats et la proposition de raccordement ont été [signalés à Nils sur la PR nº 2](https://github.com/thomassbgn/BudgetAI/pull/2#issuecomment-7458635705).
- C1 reste ouverte. La revue commune doit retenir un seul contrat de date et de contexte (`RunContext`, état et décision), puis aligner le retour de `retrieve`, les événements d’outils et les traces. Conserver la protection de la PR nº 2 contre le rejeu et raccorder l’agent avant de relancer les tests d’isolation, de confirmation et d’annulation. C2 attend ces vérifications. Aucune campagne n’a été lancée.

## 6 décembre 2026 — Données, agent et interface

| Tâche | État |
| --- | --- |
| A1 | Installation vérifiée sur le poste de Nils avec Python 3.12.15 dans `.venv`. Les quatre tests de fondation passent. |
| A2 | Contrat provisoire utilisé pour avancer avec des adaptateurs injectés. Le modèle et les champs communs restent à valider ensemble. |
| A3 | `tests.jsonl` contient les dix tâches métier M01–M10 et les cinq demandes A01–A05. Les attendus numériques ont été recalculés indépendamment depuis le CSV. Les 25 cas D/U et les références documentaires dépendent du corpus. |
| N1 | CSV, création d’une base par essai et quatre outils validés localement. Le CSV contient 100 transactions fictives avec la graine 20261130. |
| N2 | Boucle agent, traces et cycle de confirmation vérifiés avec des adaptateurs de test. Vérifications ponctuelles avec Qwen3 sur une base en mémoire. |
| N3 | Interface Streamlit vérifiée avec le service simulé. Le niveau 3 est sélectionnable et utilise le même agent que le niveau 2, avec `rerank=True`. |
| C1–D2 | Le routeur commun est en place. L’intégration réelle et la comparaison attendent le client LLM, le corpus, la recherche et le reranker. |
| E1–E4 | La campagne de 200 essais, le contrôle du pass³, l’analyse des échecs, le rapport final et la vidéo restent à faire après l’intégration. |

### Contrat utilisé pour les essais

- `main.run(level, message, history, context)` est partagé par l’interface et la future évaluation. L’historique utilise des entrées `role` et `content`. Le contexte reçoit la connexion `db`, une `reference_date` ISO et, pour l’évaluation, `scenario_id` et `attempt`. Les fonctions `generate` et `retrieve` peuvent y être injectées pour les tests.
- `generate(messages, tools=None)` retourne `text`, `tool_calls` (champs `id`, `name`, `arguments`) et `tokens` (`input`, `output`). Les arguments d’un appel peuvent être un objet ou une chaîne JSON. Le texte final contient un objet avec `answer`, `status` et `citations` (liste de `chunk_id`). Une relance de format peut se faire sans outils, dans le budget du tour. Les arguments d’écriture restent en centimes. Les montants des résultats envoyés au modèle sont convertis en euros par Python.
- `retrieve(query, k=5, rerank=False)` retourne les passages ordonnés avec `doc_id`, `chunk_id`, `text` et `score`. Au niveau 3, la liste peut exposer `candidates_before` pour tracer les rangs avant reclassement. La trace distingue les passages, les résultats des outils, les événements de confirmation, les tokens par appel et la durée. L’évaluation pourra écrire une ligne JSONL par tour à partir de `result["trace"]`.
- L’interface garde l’action en attente en session. Un bouton transmet `decision` (`confirm` ou `cancel`) et `action_id` avec l’action courante. Une nouvelle demande la remplace et un changement de niveau la retire. SQLite utilise l’identifiant d’action comme identifiant de l’objectif pour empêcher une deuxième insertion après rejeu.
- Les oracles de `tests.jsonl` restent dans l’évaluation. Chaque statut attendu correspond à un tour. Les contraintes métier indiquent les appels requis et interdits. L’état final se vérifie dans SQLite à partir de `expected_db_delta`.

### Vérifications locales

| Mois 2026 | Transactions | Revenus | Dépenses | Solde |
| --- | ---: | ---: | ---: | ---: |
| Septembre | 33 | 2 250,00 € | 1 806,79 € | 443,21 € |
| Octobre | 33 | 2 250,00 € | 1 984,24 € | 265,76 € |
| Novembre | 34 | 2 375,00 € | 1 845,79 € | 529,21 € |

- En novembre, le logement est le poste principal avec 857,00 €. Une baisse de 15 % économise 128,55 € et porte le solde simulé à 657,76 €. Le taux d’épargne de novembre vaut 22,28 %.
- Le logement et le transport représentent ensemble 54,54 % des dépenses de novembre. Un essai local avait donné 54,55 % dans le texte généré malgré les bons montants. Python fournit maintenant la part arrondie dans le résultat de l’outil. Le scénario M04 rejoué a donné 54,54 %.
- `qwen3:8b` est installé dans Ollama (ID `500a1f067a9f`, quantification Q4_K_M). Des essais avec un adaptateur local temporaire et un passage simulé ont vérifié l’enchaînement budget puis simulation et le remplacement d’un objectif de 200 € par 350 €. Une relance bornée récupère un appel de simulation omis dans le scénario M01. La base était vide avant l’accord et contenait le seul objectif de 350 € après l’accord. Le client et la configuration pour la campagne restent à fixer. L’adaptateur commun devra limiter chaque sortie à 768 tokens. L’agent s’arrête à six étapes, quatre appels d’outils par étape ou 12 000 tokens cumulés estimés.
- Le serveur Streamlit a répondu HTTP 200 sur son point de contrôle local. Les tests de l’interface couvrent le sélecteur, l’historique isolé, les sources et la trace, les tokens, la confirmation, l’annulation et la réinitialisation.
- `pytest -q` dans l’environnement Python 3.12.15 donne 40 tests réussis en 7,38 s. `python -m pip check` valide les dépendances. La suite complète a été vérifiée hors du bac à sable après un échec intermittent de chargement de la DLL FAISS dans celui-ci. Les essais ponctuels avec Ollama utilisent des passages simulés et des bases jetables. La mesure comparative reste à faire avec le corpus final.

Prochaine étape commune. Relire A2 et A3, brancher les adaptateurs réels dans le routeur, puis vérifier les quatre niveaux avec les mêmes paramètres et le corpus figé avant toute mesure.

## 6 décembre 2026 — Résolution de la PR nº 2

- Les conflits de `main.py` et de `PROGRESS.md` sont résolus. Le routeur garde les types du contrat A2 ainsi que le contexte dictionnaire, les adaptateurs et la date de référence attendus par l’interface et l’agent de Nils.
- `agent.py`, `app.py`, `tools.py`, les transactions et les 15 scénarios métier et ambigus sont repris à l’identique.
- Tests hors réseau dans l’arbre de fusion. `python -m pytest -q tests/test_agent.py tests/test_integration.py tests/test_tools.py tests/test_contracts.py` : 45 réussites. `python -m pytest -q` : 49 réussites.
- Le passage des niveaux réels au contexte A2 ainsi que le raccordement des implémentations LLM et RAG restent en C1 et dans la PR nº 4.

## 6 décembre 2026 — Rapprochement de la PR nº 4 avec main

- Les conflits de `main.py`, `PROGRESS.md` et `tests.jsonl` sont résolus. Les 40 scénarios comprennent les 15 lignes de Nils à l’identique. Le routeur garde le contexte typé des niveaux 0 et 1 et accepte le dictionnaire utilisé par Streamlit. Pour l’agent, les adaptateurs transmettent les passages au format attendu et normalisent les appels d’outils précédents pour le client LLM.
- Tests hors réseau après résolution. `python -m pytest -q tests/test_agent.py tests/test_integration.py tests/test_tools.py tests/test_llm.py tests/test_rag.py tests/test_eval.py tests/test_contracts.py` : 68 réussites. `pytest -q` : 72 réussites. Un test de raccordement vérifie l’aller-retour d’un résultat d’outil entre l’agent et le client avec un LLM simulé et la base SQLite de test.
- La PR nº 4 est préparée pour la revue de Nils. L’évaluation en contexte typé au niveau 2, la validation Ollama de bout en bout et le choix du reranking restent en C1/C2 et D1. Aucune campagne n’a été lancée.

## 8 décembre 2026 — Intégration C1

- Les PR nº 2 et nº 4 sont fusionnées. `thomas/llm-rag` a été synchronisée avec `main` (`a9277c0`). Streamlit et `eval.py` utilisent le même `RunContext` et `main.run` aux niveaux 0 à 2. Les tris, les résultats d’outil et la décision sont normalisés pour l’évaluateur. Les limites de l’agent et du client utilisent le même plafond de 1 024 tokens de sortie.
- Qwen3 4B initial a tronqué les demandes métier M01, M07 et M08 avant tout outil. Le profil de mesure garde un Qwen3 4B local et utilise la variante Instruct 2507 Q4_K_M pour les quatre niveaux. `results/initial/protocol.json` fixe le modèle, les paramètres et les empreintes des trois jeux de données.
- Tests réels Ollama. N0 et N1 ont répondu à D01, N1 s’est abstenu sur U02. En N2, M07 et M08 ont calculé le solde de 529,21 € et attendu une décision. M07 a enregistré une seule ligne à 200 € par mois après accord. M08 a laissé la base intacte après l’annulation.
- Tests hors réseau : 68 ciblés, 72 dans la suite complète, `pip check` sans conflit. C1 validée. La mesure initiale sauvegarde chaque essai et sa trace pendant l’exécution.

## 8 décembre 2026 — Mesure initiale C2

- `python eval.py --run --initial --protocol results/initial/protocol.json --confirm-protocol --results results/initial` : 120 essais réels terminés, annotés et reproductibles dans `results/initial/metrics.csv`. Exactitude N0 42,5 %, N1 62,5 %, N2 10 %. Le N2 réussit trois tâches métier sur dix, avec 23 erreurs techniques sur 40. Confirmations M07/M08 conformes aux écritures attendues.
- Rappel@5 dense de 97,5 % et MRR@5 de 95 %. D10 perd `objectif` au rang 6. D06 et D15 reçoivent leur fiche pertinente au rang 2. Les erreurs d’outil et de format du N2 sont traitées séparément du reclassement.

## 8 décembre 2026 — Reranking D1 et comparaison D2

- CrossEncoder mMARCO multilingue `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` sur CPU, révision `1427fd652930e4ba29e8149678df786c240d8825`. Il reclasse les 12 candidats denses pour transmettre les 5 premiers au niveau 3. Les 73 tests passent.
- Sur les 20 questions documentaires, le pilote à index chaud (`results/rerank-pilot.json`) donne un Recall@5 de 97,5 % → 100 % et un MRR@5 de 95 % → 100 %. `objectif` remonte du rang 6 au rang 3 sur D10. D06 et D15 remontent leur source principale du rang 2 au rang 1. Durée moyenne de recherche 36 ms en dense et 1 661 ms avec reranking sur ce pilote.
- Correction commune N2/N3 à la suite de C2. Les questions de méthode passent par le parcours documentaire et les demandes de calcul, de consultation ou d’action activent les outils. Les deux niveaux utilisent la même règle, les mêmes limites et le même agent. Le comparatif final ne varie que sur le classement des passages.
- Essai Ollama sur le même D10 aux niveaux 2 et 3, avec citation `achat:1` dans les deux cas. N3 s’abstient sur U02 et enregistre l’objectif M07 à 200 € une seule fois après confirmation. Quatre essais et leurs traces dans `results/rerank-ollama-pilot.jsonl`.

## 8 décembre 2026 — Campagne finale et rendu

- `python eval.py --run --protocol results/protocol.json --confirm-protocol` a terminé les 200 essais Ollama (40/40/60/60). Le protocole verrouille les empreintes des données, du modèle et la révision du reranker. Les réponses brutes, les 232 traces, les annotations et la configuration sont dans `results/`.
- `python eval.py` régénère `results/metrics.csv` avec 40 cas notés par niveau. Exactitude N0–N3 de 42,5 %, 62,5 %, 45 % et 47,5 %. Entre N2 et N3, rappel@5 de 97,5 % à 100 %, MRR@5 de 95 % à 100 %, succès métier et pass³ de 30 % à 40 %. La latence moyenne passe de 33,92 s à 43,17 s. Les six écritures SQLite suivent chacune une confirmation avec les arguments de l’action en attente.
- `results/failure-analysis.json` documente cinq échecs avec leurs traces et leur effet observable. Le [rapport PDF](output/pdf/BudgetAI-rapport.pdf) compte trois pages. La [vidéo](output/video/BudgetAI-demonstration.mp4) dure 3 min 10 s et rejoue quatre cas enregistrés avec narration, de la citation à l’écriture confirmée.
- `python -m pytest -q` : 73 tests réussis. Dans un clone propre avec l’environnement Python 3.12 existant, `python -m pytest -q --basetemp <dossier-dédié>` donne aussi 73 réussites. `python -m pip check` valide les dépendances, `python eval.py` régénère le même CSV et le point de contrôle Streamlit répond HTTP 200. Le contrôle des fichiers suivis ne relève aucun motif de secret connu.
- Les trois fichiers d’entrée conservent les fins de ligne de la campagne à l’extraction Git, y compris si `core.autocrlf` est désactivé. Les empreintes du protocole restent inchangées. PDF relu page par page, vidéo vérifiée visuellement et flux H.264/AAC décodés intégralement.
- Reste la revue de Nils sur l’état final et le pass³, puis la revue commune des livrables et la fusion.

## 14 décembre 2026 — Calcul du budget dans Streamlit

- La trace d’une demande de totaux personnels au niveau 2 montrait deux réponses du modèle sans appel SQLite, puis une abstention fondée sur les fiches documentaires. Aux niveaux 2 et 3, l’agent relance une fois `calculate_budget` si une demande de totaux personnels avec une période reçoit une réponse sans calcul, sauf si le modèle demande une précision.
- Pour la formulation qui demande les quatre indicateurs d’un seul mois nommé, l’agent peut appeler directement `calculate_budget` si le modèle omet l’appel. Un essai Ollama au niveau 2 avec une abstention dans l’historique a renvoyé les revenus, les dépenses, le solde et le taux attendus, avec un appel SQLite réussi dans la trace.
- Les tests de régression couvrent la relance et le calcul direct. `python -m pytest -q` donne 75 réussites.

## 14 décembre 2026 — Présentation de BudgetAI

- Nouveau thème Streamlit vert profond et menthe, avec motifs euro, pourcentage et histogramme en arrière-plan. Le niveau et la réinitialisation sont regroupés, et le chat vide affiche un exemple adapté au niveau choisi.
- Contrôle visuel dans Chrome à 1 440 et 390 px, sans défilement horizontal. Les 75 tests passent, dont ceux du chat, de l’isolation des niveaux et de la confirmation des objectifs.

## 14 décembre 2026 — Vérification du sujet et rapport de quatre pages

- Revue des livrables de la section 4 du sujet : README, `requirements.txt`, `.env.example`, aucun secret suivi (`.env` ignoré), `tests.jsonl` à 40 cas (20/5/10/5, IDs uniques), résultats bruts N0–N3 (40/40/60/60 lignes), 232 traces, annotations et `failure-analysis.json`. `python eval.py` régénère `results/metrics.csv` à l’identique. `pytest -q --basetemp <dossier-dédié>` : 75 réussites.
- Requêtes réelles relancées (Streamlit sur le port 8502 et `main.run`) : N0 et N1 s’abstiennent sur le solde de novembre, N2 et N3 appellent `calculate_budget` et annoncent 529,21 €. Au niveau 2, l’objectif Vacances à 200 € passe en `confirmation_required`, puis le clic Confirmer l’enregistre sans appel au modèle (0 token, 25 ms).
- Le [rapport PDF](output/pdf/BudgetAI-rapport.pdf) passe à quatre pages, au style de l’interface, et ajoute le schéma d’architecture, les choix justifiés par des mesures, la démonstration multi-niveaux, le tableau N0–N3, les cinq échecs, les limites et le coût. Sa source est [BudgetAI-rapport.html](output/pdf/BudgetAI-rapport.html), imprimée avec Edge sans en-tête. Le tableau mesure le code de la campagne du 8 décembre ; le rapport précise que la relance de `calculate_budget` du 14 décembre n’y est pas incluse.
- Reste la revue commune du rapport et, si l’équipe le souhaite, une nouvelle campagne pour mesurer le code du 14 décembre.

## 14 décembre 2026 — Vidéo de démonstration sur l’application réelle

- Playwright (Chromium 1248) pilote Streamlit sur le port 8502 avec le modèle Ollama local et capture chaque étape en 1920 × 1080 : D03 au niveau 1 (réponse et source `repartition`), U01 au niveau 1 (abstention), M05 au niveau 3 (deux appels `simulate_savings`, 17,51 € et 43,77 € d’économie, trace dépliée), M07 au niveau 2 (solde 529,21 €, action en attente, clic Confirmer, `outcome: confirmed`, 0 token).
- Seules les attentes du modèle sont raccourcies, avec un bandeau « traitement local accéléré ». La vidéo [BudgetAI-demonstration-app.mp4](output/video/BudgetAI-demonstration-app.mp4) dure 3:00, en H.264 1080p 30 i/s sans piste audio. Les transitions sont adoucies : fondu avec léger zoom autour des cartes titre, fondu court entre les plans. Les images et les minutages des chapitres sont ceux de l’enregistrement d’origine.
- Le [texte de voix-off](output/video/BudgetAI-voix-off.txt) suit les minutages des chapitres. Reste l’enregistrement de la voix.
