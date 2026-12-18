import sqlite3
from contextlib import closing
from pathlib import Path

import faiss
import numpy as np
import pandas as pd
import streamlit
from dotenv import dotenv_values
from openai import OpenAI
from sentence_transformers import CrossEncoder, SentenceTransformer


def test_project_dependencies_can_be_loaded():
    # Accéder aux classes charge aussi les exports éventuellement différés.
    assert all(callable(symbol) for symbol in (
        OpenAI, SentenceTransformer, CrossEncoder, streamlit.write,
    ))


def test_cpu_faiss_can_index_vectors():
    vectors = np.eye(2, dtype=np.float32)
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)

    scores, indices = index.search(vectors, k=1)

    assert indices.ravel().tolist() == [0, 1]
    assert scores.ravel().tolist() == [1.0, 1.0]


def test_pandas_can_read_sqlite():
    with closing(sqlite3.connect(":memory:")) as connection:
        frame = pd.read_sql_query("SELECT 1 AS value", connection)

    assert frame["value"].tolist() == [1]


def test_environment_example_targets_openai_without_key():
    example = Path(__file__).resolve().parents[1] / ".env.example"

    assert dotenv_values(example, interpolate=False) == {
        "LLM_API_KEY": "",
        "LLM_MODEL": "gpt-6-luna",
        "LLM_BASE_URL": "https://api.openai.com/v1",
    }
