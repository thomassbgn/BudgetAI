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

Le modèle commun retenu est Qwen3 4B Instruct 2507. Démarrez Ollama et installez le modèle avec `ollama pull qwen3:4b-instruct-2507-q4_K_M`. Le client Python utilise le serveur local. Renseignez votre fichier `.env` comme suit, puis gardez-le sur votre machine.

```dotenv
LLM_API_KEY=ollama
LLM_MODEL=qwen3:4b-instruct-2507-q4_K_M
LLM_BASE_URL=http://127.0.0.1:11434/v1
```

La valeur `ollama` est fournie au SDK pour l’accès au serveur local. L’empreinte du modèle, la version du serveur et les paramètres communs aux quatre niveaux figurent dans [le contrat A2](CONTRACTS.md).

## Tests et évaluation

Pour valider l’installation, activez l’environnement avec `.\.venv\Scripts\Activate.ps1` sous PowerShell ou `source .venv/bin/activate` sous macOS ou Linux, puis exécutez `python -m pip check` et `pytest -q`. Les tests fonctionnent hors réseau, avec des modèles simulés. Le niveau 1 charge l’encodeur `intfloat/multilingual-e5-small` sur CPU au premier appel et garde l’index FAISS en mémoire.

`python eval.py` reproduit le tableau à partir des fichiers bruts et annotations dans `results/`. Les compteurs de couverture indiquent combien d’essais ou d’affirmations ont été annotés. Un résultat inconnu est laissé vide dans le CSV. Chaque ligne d’`annotations.jsonl` identifie un essai par `scenario_id`, `level` et `attempt`. `facts_ok` valide les faits attendus et leur attribution. `numeric_ok` peut trancher une formulation numérique équivalente, par exemple une baisse exprimée avec un montant positif. Pour la fidélité, `claims_total` et `claims_supported` comptent les affirmations documentaires vérifiables et celles étayées par les passages cités. Les statuts, les citations, les outils et les écritures sont vérifiés séparément par le code.

`python eval.py --results results/initial` reproduit le tableau des 120 essais N0–N2. La mesure finale comporte 200 essais. Le protocole approuvé contient `mode` (`initial` ou `final`), `llm` (`model`, `model_digest`, `ollama_version`, `temperature`, `max_output_tokens`, `timeout_seconds`, `reasoning`), `sha256` (empreintes de `corpus.jsonl`, `transactions.csv` et `tests.jsonl`) et, pour la finale, `reranker` (`model`, `revision`). Le code vérifie ces valeurs avant les appels. Pour une nouvelle exécution, ajoutez `--run --protocol chemin/protocole.json --confirm-protocol`, `--initial` pour la mesure initiale et `--results` avec un dossier neuf.

## Livrables

- [Rapport comparatif (PDF, 3 pages)](output/pdf/BudgetAI-rapport.pdf)
- [Démonstration commentée (MP4, 3 min 10 s)](output/video/BudgetAI-demonstration.mp4), à partir des réponses et traces enregistrées pendant la campagne.
- [Métriques finales (CSV)](results/metrics.csv) et [analyse de cinq échecs (JSON)](results/failure-analysis.json)
