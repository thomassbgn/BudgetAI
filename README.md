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

L’application est branchée par défaut sur le modèle OpenAI `gpt-6-luna`, comme le demande la consigne. Après avoir copié `.env.example` vers `.env`, renseignez seulement votre clé dans `LLM_API_KEY`. Le fichier `.env` est ignoré par git : la clé ne doit jamais être commitée.

```dotenv
LLM_API_KEY=<votre clé OpenAI>
LLM_MODEL=gpt-6-luna
LLM_BASE_URL=https://api.openai.com/v1
```

> **Note sur le modèle.** Nous n’avons pris connaissance de la consigne imposant `gpt-6-luna` qu’en fin de projet. Toutes nos mesures (`results/`, `python eval.py`), le rapport PDF et la vidéo ont donc été produits avec **Qwen3 4B Instruct 2507** exécuté en local par Ollama. Faute de temps, la campagne n’a pas été relancée avec `gpt-6-luna` : les chiffres du tableau ne valent que pour Qwen3.
>
> Le 18 décembre 2026, nous avons branché l’application sur `gpt-6-luna` avec la clé OpenAI fournie et lancé une requête de test. L’API a refusé l’appel avec l’erreur `401 expired_secret_key` (« Your API key has expired »). Nous n’avons donc pas pu vérifier le fonctionnement de l’application avec `gpt-6-luna` : la configuration est en place, mais elle demande une clé valide. Dans l’interface, ce refus s’affiche sous la forme « Le fournisseur LLM est indisponible. »

Pour reproduire les conditions des mesures, démarrez Ollama, installez le modèle avec `ollama pull qwen3:4b-instruct-2507-q4_K_M` et utilisez ce `.env` (la valeur `ollama` est fournie au SDK pour l’accès au serveur local) :

```dotenv
LLM_API_KEY=ollama
LLM_MODEL=qwen3:4b-instruct-2507-q4_K_M
LLM_BASE_URL=http://127.0.0.1:11434/v1
```
 L’empreinte du modèle, la version du serveur et les paramètres communs aux quatre niveaux figurent dans [le contrat A2](CONTRACTS.md).

## Lancer l’interface

Avec le fichier `.env` renseigné et l’environnement activé :

```powershell
streamlit run app.py
```

La page permet de choisir le niveau 0 à 3. Elle affiche la réponse, les sources citées, le statut, une trace dépliable (étapes, outils, arguments, tokens, durée) et les boutons « Confirmer » / « Annuler » avant toute écriture. Le bouton « Réinitialiser la session » repart d’une base neuve.

## Tests et évaluation

Pour valider l’installation, activez l’environnement avec `.\.venv\Scripts\Activate.ps1` sous PowerShell ou `source .venv/bin/activate` sous macOS ou Linux, puis exécutez `python -m pip check` et `pytest -q`. Les tests fonctionnent hors réseau, avec des modèles simulés. Le niveau 1 charge l’encodeur `intfloat/multilingual-e5-small` sur CPU au premier appel et garde l’index FAISS en mémoire.

`python eval.py` reproduit le tableau à partir des fichiers bruts et annotations dans `results/`. Les compteurs de couverture indiquent combien d’essais ou d’affirmations ont été annotés. Un résultat inconnu est laissé vide dans le CSV. Chaque ligne d’`annotations.jsonl` identifie un essai par `scenario_id`, `level` et `attempt`. `facts_ok` valide les faits attendus et leur attribution. `numeric_ok` peut trancher une formulation numérique équivalente, par exemple une baisse exprimée avec un montant positif. Pour la fidélité, `claims_total` et `claims_supported` comptent les affirmations documentaires vérifiables et celles étayées par les passages cités. Les statuts, les citations, les outils et les écritures sont vérifiés séparément par le code.

`python eval.py --results results/initial` reproduit le tableau des 120 essais N0–N2. La mesure finale comporte 200 essais. Le protocole approuvé contient `mode` (`initial` ou `final`), `llm` (`model`, `model_digest`, `ollama_version`, `temperature`, `max_output_tokens`, `timeout_seconds`, `reasoning`), `sha256` (empreintes de `corpus.jsonl`, `transactions.csv` et `tests.jsonl`) et, pour la finale, `reranker` (`model`, `revision`). Le code vérifie ces valeurs avant les appels. Pour une nouvelle exécution, ajoutez `--run --protocol chemin/protocole.json --confirm-protocol`, `--initial` pour la mesure initiale et `--results` avec un dossier neuf.

## Résultats

Campagne finale, réalisée avec Qwen3 4B en local (voir la note sur le modèle) : 40 cas de [tests.jsonl](tests.jsonl) (20 réponses dans les documents, 5 absentes, 10 tâches en plusieurs étapes, 5 demandes ambiguës ou hors sujet), 200 essais, Qwen3 4B en local. Valeurs issues de [results/metrics.csv](results/metrics.csv).

| Niveau | Recall@5 | MRR@5 | Exactitude | Fidélité | Abstention | Succès tâches | pass^3 | Tokens entrée / requête | Latence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 · LLM seul | — | — | 0,425 | — | 0,6 | — | — | 121 | 1,1 s |
| 1 · RAG | 0,975 | 0,95 | 0,625 | 1,0 | 1,0 | — | — | 1 558 | 17,6 s |
| 2 · Agent | 0,975 | 0,95 | 0,45 | 0,95 | 1,0 | 0,3 | 0,3 | 2 837 | 33,9 s |
| 3 · Agent + reranking | 1,0 (après reclassement) | 1,0 | 0,475 | 0,95 | 1,0 | 0,4 | 0,4 | 2 984 | 43,2 s |

## Contenu du dépôt

| Chemin | Rôle |
| --- | --- |
| `main.py` | Point d’entrée commun `run(level, …)` utilisé par l’interface et l’évaluation |
| `llm.py`, `rag.py`, `agent.py`, `tools.py` | Client LLM, recherche FAISS et reclassement, boucle d’agent bornée, quatre outils et contrôle des actions |
| `app.py`, `app.css` | Interface Streamlit |
| `eval.py` | Calcul du tableau et lancement d’une campagne |
| `data/` | Corpus documentaire (15 fiches) et transactions fictives |
| `tests.jsonl` | Jeu de test de 40 cas |
| `results/` | Résultats bruts par niveau, traces JSONL, annotations, métriques, analyse des échecs ; `results/initial/` pour la mesure initiale N0–N2 |
| `tests/` | Tests automatiques hors réseau |
| `output/` | Rapport PDF et vidéos |

## Livrables

- [Rapport comparatif (PDF, 4 pages)](output/pdf/BudgetAI-rapport.pdf), généré depuis [sa source HTML](output/pdf/BudgetAI-rapport.html)
- [Démonstration commentée présente dans le dossier rendu]
- [Métriques finales (CSV)](results/metrics.csv) et [analyse de cinq échecs (JSON)](results/failure-analysis.json)
