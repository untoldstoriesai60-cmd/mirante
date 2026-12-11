-- Extensões usadas pelo Mirante. A API também tenta criá-las na inicialização.
CREATE EXTENSION IF NOT EXISTS vector;
DO $$
BEGIN
  CREATE EXTENSION IF NOT EXISTS age;
EXCEPTION WHEN OTHERS THEN
  RAISE NOTICE 'Apache AGE indisponível: %', SQLERRM;
END $$;
