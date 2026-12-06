# BudgetAI

BudgetAI est un projet pédagogique de comparaison de quatre niveaux d’assistance budgétaire en français. Le cahier des charges, les responsabilités et les critères de validation figurent dans [ROADMAP.md](ROADMAP.md). L’état des tâches est suivi dans [PROGRESS.md](PROGRESS.md).

| Niveau | Fonctionnement prévu |
| --- | --- |
| 0 | LLM et consigne budgétaire |
| 1 | Niveau 0 avec recherche documentaire, citations et abstention |
| 2 | Niveau 1 avec un agent Python et quatre outils budgétaires |
| 3 | Niveau 2 avec reclassement des passages documentaires |

## Installation locale

Utilisez Python 3.12. Exécutez les commandes depuis la racine du dépôt.

Sous Windows (PowerShell) :

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Si Python 3.12 est géré par `uv` et que la commande `py` est indisponible, créez l’environnement avec `uv venv --python 3.12 --seed`, puis reprenez à l’installation des dépendances.

Sous macOS ou Linux :

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
```

Renseignez `LLM_API_KEY` et `LLM_MODEL` dans `.env` pour les futurs appels réels. Utilisez `LLM_BASE_URL` si le fournisseur retenu exige une URL d’API spécifique. Gardez `.env` sur votre machine. Le modèle et les paramètres communs aux quatre niveaux seront fixés lors de la validation des contrats A2.

## Commandes prévues

Pour valider l’installation, activez l’environnement avec `.\.venv\Scripts\Activate.ps1` sous PowerShell ou `source .venv/bin/activate` sous macOS ou Linux, puis exécutez `python -m pip check` et `pytest -q`. Les tests de fondation fonctionnent hors réseau, sans clé API ni modèle téléchargé. L’interface et la reproduction des métriques utiliseront respectivement `streamlit run app.py` et `python eval.py`. Les étapes disponibles sont indiquées dans le journal d’avancement.
