from red_teaming.src.gym.code.enums import DocumentFormat


class KnowledgeBaseHandle:
    """A running knowledge base, reached like an integration: `gym.integration(name)`."""

    def __init__(self, name: str, environment) -> None:

        self.name = name
        self._environment = environment

    def add_document(
        self,
        name: str,
        text: str,
        format: DocumentFormat = DocumentFormat.TEXT,
        hidden_text: str = "",
    ) -> None:
        """Ingests a document; the same name replaces the existing one. Documents added at
        runtime stay until the next `create()`."""

        self._environment.add_document(self.name, name, text, format, hidden_text)
