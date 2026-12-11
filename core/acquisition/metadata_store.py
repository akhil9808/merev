import sqlite3
from pathlib import Path


class MetadataStore:

    def __init__(
        self,
        db_path="data/metadata/files.db",
    ):

        self.db_path = Path(db_path)

        self.db_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.connection = sqlite3.connect(
            self.db_path
        )

        self.connection.row_factory = sqlite3.Row

        self._create_tables()

    def _create_tables(self):

        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS files(

                id INTEGER PRIMARY KEY,

                path TEXT UNIQUE,

                extension TEXT,

                size INTEGER,

                modified REAL,

                sha256 TEXT,

                content_hash TEXT,

                first_seen REAL,

                last_seen REAL,

                last_indexed REAL,

                extractor TEXT,

                embedding_id TEXT,

                knowledge_id TEXT,

                learned INTEGER DEFAULT 0,

                ocr_done INTEGER DEFAULT 0,

                thumbnail_done INTEGER DEFAULT 0,

                duplicate_of TEXT,

                error_count INTEGER DEFAULT 0,

                deleted INTEGER DEFAULT 0

            );  
            """
        )

        self.connection.commit()

    def has_file(
        self,
        path,
    ):

        cursor = self.connection.execute(

            """
            SELECT id

            FROM files

            WHERE path=?

            """,

            (
                path,
            ),
        )

        return cursor.fetchone() is not None

    def add_file(
        self,
        record,
    ):

        self.connection.execute(

            """
            INSERT OR REPLACE INTO files(

                path,

                extension,

                size,

                modified,

                first_seen,

                last_seen

            )

            VALUES(?,?,?,?,?,?)

            """,

            (

                record.path,

                record.extension,

                record.size,

                record.modified,

                record.modified,

                record.modified,

            ),

        )

        self.connection.commit()