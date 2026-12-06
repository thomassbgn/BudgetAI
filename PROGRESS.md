# Avancement de BudgetAI

## 6 décembre 2026 — Fondation A1

- État initial vérifié à `b3c5e05` sur `main`. Le dépôt ne contenait que `ROADMAP.md`. L’unique branche distante était `origin/main`.
- Travail effectué sur `thomas/llm-rag`. Préparation du README, des dépendances Python 3.12, des variables d’environnement sans valeur réelle et des exclusions Git pour les secrets, les caches, les bases et les index générés.
- Ajout de tests de fondation hors réseau pour les dépendances, FAISS CPU, SQLite avec pandas et le modèle de configuration `.env.example`.
- Installation depuis `requirements.txt` réussie sous Windows avec Python 3.12.15 dans un environnement virtuel neuf. `python -m pip check` ne signale aucune dépendance incompatible.
- Tests exécutés hors réseau. `python -m pytest -q tests/test_setup.py` : 4 réussites en 40,70 s. `pytest -q` : 4 réussites en 15,15 s.
- `git check-ignore` confirme l’exclusion de `.env`, `.env.local`, `.streamlit/secrets.toml`, de l’environnement virtuel et des fichiers SQLite/FAISS générés. Le modèle `.env.example` reste versionnable avec les trois champs vides. Aucun motif de clé secrète détecté dans les fichiers du projet.
- La fondation est intégrée à `main` via la PR nº 1. La vérification sur le poste de Nils figure dans la section Données, agent et interface.

## 6 décembre 2026 — Vérification locale du modèle pour A2

- Ollama `0.40.21` répond sur `127.0.0.1:11434`. Modèle local `qwen3:4b` (Q4_K_M), empreinte `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
- Test depuis le venv avec `openai==2.54.0` sur `/v1/chat/completions`. À température `0` et avec un plafond de `1024` tokens de sortie, trois requêtes ont réussi. Génération texte en français, appel JSON structuré `calculate_budget` avec les dates attendues, puis réponse correcte après un résultat simulé. Le serveur a fourni les compteurs d’entrée et de sortie pour les trois requêtes.
- L’essai à `256` tokens de sortie a été tronqué avant l’appel d’outil. Un essai avec `reasoning_effort="none"` a renvoyé du raisonnement dans le contenu. L’échange réussi utilisait le réglage de raisonnement par défaut d’Ollama et l’appel d’outil a consommé `498` tokens de sortie selon l’API. Les tests de compatibilité restent distincts des mesures de campagne.
- Ollama tourne comme service système local et le venv utilise le SDK `openai`. Aucun paquet Python `ollama` n’est requis pour cette intégration. Le test utilisait des paramètres explicites, le fichier `.env` local reste à configurer pour BudgetAI.

## 6 décembre 2026 — Contrat A2 validé

- Contrat v1 approuvé par Thomas et consigné dans [CONTRACTS.md](CONTRACTS.md) avec les types Python de `main.py`, les exemples JSON/JSONL et les mocks réutilisables de `tests/conftest.py`. Nils dispose des interfaces pour développer ses modules. Le modèle commun est `qwen3:4b` sous Ollama `0.40.21`, avec l’empreinte ci-dessus, à température `0` et avec un plafond de `1024` tokens de sortie par appel.
- Budget N2/N3 fixé à `12000` tokens par tour, 6 appels LLM et 4 appels d’outils par réponse LLM. Le contrat précise l’estimation avant appel, le traitement de l’usage inconnu, la sérialisation des confirmations et la portée exacte des traces.
- Nouvelle vérification réelle via `openai==2.54.0` sur le serveur local. Empreinte et version conformes. `calculate_budget` et `get_transactions` ont chacun renvoyé un appel JSON avec les arguments attendus, puis une réponse correcte après un résultat d’outil simulé. Les appels structurés ont utilisé respectivement 420 et 495 tokens de sortie. Aucun outil métier ou fichier SQLite réel n’a été utilisé pour cet essai.
- `python -m pytest -q tests/test_contracts.py` : 9 réussites en 0,10 s. `pytest -q` : 13 réussites en 19,11 s. `python -m pip check` : aucune dépendance incompatible. Les tests de contrat vérifient les signatures, les échanges JSON, la sérialisation de la trace, les classements simulés et les retours de confirmation/annulation. L’exécution réelle des outils et les protections contre le rejeu seront vérifiées en N2.
- A2 terminée. A1 reste ouverte tant que l’installation sur la machine de Nils n’a pas été vérifiée. Le routeur sera raccordé aux composants pendant le développement et l’intégration.
- Le contrat A2 de Thomas est intégré à `main` via la PR nº 3. Les composants LLM et RAG restent en revue dans la PR nº 4.

## Tâches de Thomas et dépendances

| Tâche | Travail | Prérequis et état |
| --- | --- | --- |
| A1 | Fondation du dépôt | Validée sur la machine de travail. Installation à vérifier sur la machine de Nils. |
| A2 | Contrats, modèle commun versionné, trace JSONL et fixtures mockées | Validée. Interfaces et fixtures disponibles pour Thomas et Nils. |
| A3 | Scénarios et oracles | Thomas prépare les questions documentaires et sans réponse. Nils prépare les tâches métier et valide les attendus à partir du CSV. Les IDs de documents dépendent du corpus et les chiffres définitifs du CSV figé. |
| T1 → T2 | Corpus, client LLM et niveau 0, puis recherche documentaire et niveau 1 | T1 dépend d’A2. T2 dépend de T1. |
| T3 | Évaluation, métriques, traces et notation | Dépend d’A3. |
| C1 → C2 | Intégration des niveaux 0 à 2, puis mesure initiale et analyse des défauts du RAG | C1 est commun et dépend de T2 ainsi que de l’agent et de l’interface de Nils (N2 et N3). C2 dépend de T3 et C1. |
| D1 → D2 | Reranking, puis comparaison N2/N3 | D1 répond aux défauts observés en C2. Nils branche le niveau 3 dans l’interface. D2 est commun et requiert les deux niveaux comparables. |
| E1 → E4 | Campagne finale, analyse des échecs, rapport et relecture | Les 200 essais requièrent les quatre niveaux intégrés, le corpus, le CSV, les oracles figés et l’accord préalable sur le budget. Le rapport et la relecture vidéo s’appuient sur les résultats vérifiés. |

Prochaines tâches de Thomas. Préparer les scénarios documentaires et d’abstention d’A3, puis développer le corpus, le client LLM et le niveau 0 (T1). Le premier test d’acceptation de T1 vérifiera que le modèle ne reçoit ni passages documentaires ni données SQLite en N0.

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
