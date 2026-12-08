from pathlib import Path


class ContentReader:
    """Legge in sola lettura il contenuto testuale di un file.

    Il reader è stateless e riutilizzabile. Il contenuto viene solo letto e
    decodificato: non viene mai eseguito, importato o interpretato.
    """

    ENCODING = "utf-8"

    def read(self, file_path: Path) -> str:
        """Restituisce il contenuto del file decodificato come UTF-8.

        Newline, BOM e spazi sono preservati esattamente come decodificati.

        Raises:
            FileNotFoundError: il percorso non esiste.
            IsADirectoryError: il percorso è una directory.
            UnicodeDecodeError: il file non contiene UTF-8 valido.
            PermissionError: propagato senza fallback.
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"File non trovato: {path}")

        if path.is_dir():
            raise IsADirectoryError(f"Il percorso è una directory: {path}")

        # newline="" disabilita la traduzione dei newline.
        with path.open("r", encoding=self.ENCODING, newline="") as handle:
            return handle.read()
