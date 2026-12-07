"""Non-destructive startup: copy A1 only for a new database, then apply additive DDL."""
from src.event_store import initialise_database
from src.settings import Settings,load_env_file
if __name__=='__main__':
    load_env_file(); s=Settings(); initialise_database(s.database_path,s.source_database,s.generated_dir/'stations.csv'); print(f'Ready: {s.database_path}; history preserved')
