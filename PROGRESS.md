# Avancement de BudgetAI

## 6 décembre 2026 — Fondation A1

- État initial vérifié à `b3c5e05` sur `main`. Le dépôt ne contenait que `ROADMAP.md`. L’unique branche distante était `origin/main`.
- Travail effectué sur `thomas/llm-rag`. Préparation du README, des dépendances Python 3.12, des variables d’environnement sans valeur réelle et des exclusions Git pour les secrets, les caches, les bases et les index générés.
- Ajout de tests de fondation hors réseau pour les dépendances, FAISS CPU, SQLite avec pandas et le modèle de configuration `.env.example`.
- Installation depuis `requirements.txt` réussie sous Windows avec Python 3.12.15 dans un environnement virtuel neuf. `python -m pip check` ne signale aucune dépendance incompatible.
- Tests exécutés hors réseau. `python -m pytest -q tests/test_setup.py` : 4 réussites en 40,70 s. `pytest -q` : 4 réussites en 15,15 s.
- `git check-ignore` confirme l’exclusion de `.env`, `.env.local`, `.streamlit/secrets.toml`, de l’environnement virtuel et des fichiers SQLite/FAISS générés. Le modèle `.env.example` reste versionnable avec les trois champs vides. Aucun motif de clé secrète détecté dans les fichiers du projet.
- A1 reste ouverte. La deuxième installation doit être vérifiée sur la machine de Nils avec les commandes du README. L’intégration à `main` attend la validation du jalon et la revue commune prévue par la roadmap.

## Tâches de Thomas et dépendances

| Tâche | Travail | Prérequis et état |
| --- | --- | --- |
| A1 | Fondation du dépôt | Validée sur la machine de travail. Installation à vérifier sur la machine de Nils. |
| A2 | Contrats, modèle commun versionné, trace JSONL et fixtures mockées | Prochaine étape de fondation, à figer avec Nils avant le développement des niveaux. |
| A3 | Scénarios et oracles | Thomas prépare les questions documentaires et sans réponse. Nils prépare les tâches métier et valide les attendus à partir du CSV. Les IDs de documents dépendent du corpus et les chiffres définitifs du CSV figé. |
| T1 → T2 | Corpus, client LLM et niveau 0, puis recherche documentaire et niveau 1 | T1 dépend d’A2. T2 dépend de T1. |
| T3 | Évaluation, métriques, traces et notation | Dépend d’A3. |
| C1 → C2 | Intégration des niveaux 0 à 2, puis mesure initiale et analyse des défauts du RAG | C1 est commun et dépend de T2 ainsi que de l’agent et de l’interface de Nils (N2 et N3). C2 dépend de T3 et C1. |
| D1 → D2 | Reranking, puis comparaison N2/N3 | D1 répond aux défauts observés en C2. Nils branche le niveau 3 dans l’interface. D2 est commun et requiert les deux niveaux comparables. |
| E1 → E4 | Campagne finale, analyse des échecs, rapport et relecture | Les 200 essais requièrent les quatre niveaux intégrés, le corpus, le CSV, les oracles figés et l’accord préalable sur le budget. Le rapport et la relecture vidéo s’appuient sur les résultats vérifiés. |

Prochaine étape commune après la validation d’A1. S’accorder sur les types de retour de `main.run`, `llm.generate` et `rag.retrieve`, les structures d’appels d’outils et de confirmation, l’exemple de trace JSONL et le modèle versionné commun.
