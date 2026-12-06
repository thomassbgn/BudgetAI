# Avancement de BudgetAI

## 6 décembre 2026 — Fondation A1

- État initial vérifié à `b3c5e05` sur `main`. Le dépôt ne contenait que `ROADMAP.md`. L’unique branche distante était `origin/main`.
- Travail effectué sur `thomas/llm-rag`. Préparation du README, des dépendances Python 3.12, des variables d’environnement sans valeur réelle et des exclusions Git pour les secrets, les caches, les bases et les index générés.
- Ajout de tests de fondation hors réseau pour les dépendances, FAISS CPU, SQLite avec pandas et le modèle de configuration `.env.example`.
- Installation depuis `requirements.txt` réussie sous Windows avec Python 3.12.15 dans un environnement virtuel neuf. `python -m pip check` ne signale aucune dépendance incompatible.
- Tests exécutés hors réseau. `python -m pytest -q tests/test_setup.py` : 4 réussites en 40,70 s. `pytest -q` : 4 réussites en 15,15 s.
- `git check-ignore` confirme l’exclusion de `.env`, `.env.local`, `.streamlit/secrets.toml`, de l’environnement virtuel et des fichiers SQLite/FAISS générés. Le modèle `.env.example` reste versionnable avec les trois champs vides. Aucun motif de clé secrète détecté dans les fichiers du projet.
- A1 reste ouverte. La deuxième installation doit être vérifiée sur la machine de Nils avec les commandes du README. L’intégration à `main` attend la validation du jalon et la revue commune prévue par la roadmap.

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
- Publication du jalon en attente. Le contrôle automatique a refusé le push vers `origin/thomas/llm-rag` faute d’autorisation explicite pour cette destination. L’intégration à `main` attend aussi la validation d’A1 et la revue commune.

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
