from langchain_openai import OpenAIEmbeddings
from langchain_postgres import PGVector
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import settings

# instantiate once and reuse across requests
embeddings = OpenAIEmbeddings(
    model=settings.opneai_embedding_model,
    api_key=settings.openai_api_key,
)

# Native async SQLAlchemy engine using psycopy3
async_engine = create_async_engine(settings.database_url)

vectorstore = PGVector(
    embeddings=embeddings,
    collection_name=settings.collection_name,
    connection=async_engine,
    use_jsonb=True,
    async_mode=True,
)


def get_retriever(k: int = 4):
    """Returns a retriever scoped to the top-k most similar chunks."""
    return vectorstore.as_retriever(search_kwargs={"k": k})
