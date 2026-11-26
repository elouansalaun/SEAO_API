DATABASE_PATH = "./"


if __name__ == "__main__":
    from src.atom.main import build_or_update

    build_or_update(DATABASE_PATH)  # builds ./data/opendata/opendata.parquet, or updates it
