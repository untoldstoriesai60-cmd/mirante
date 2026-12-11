# PostgreSQL 16 + pgvector (busca vetorial) + Apache AGE (grafo/Cypher), a partir dos pacotes oficiais PGDG.
FROM docker.io/library/postgres:16-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends postgresql-16-pgvector \
 && (apt-get install -y --no-install-recommends postgresql-16-age \
     || echo "AVISO: pacote Apache AGE indisponível; o Mirante funciona sem Cypher") \
 && rm -rf /var/lib/apt/lists/*

COPY init.sql /docker-entrypoint-initdb.d/10-extensions.sql
