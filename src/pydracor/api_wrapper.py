#!/usr/bin/env python
from __future__ import annotations

from enum import Enum
from types import ModuleType
from typing import Any, List, Optional

from pydracor_base import Client
from pydracor_base.api.dts import (
    dts_entrypoint,
    get_dts_collection,
    get_dts_document,
    get_dts_navigation,
)
from pydracor_base.api.public import (
    api_info,
    corpus_metadata,
    corpus_metadata_csv_endpoint,
    get_characters,
    get_characters_csv,
    list_corpora,
    list_corpus_content,
    network_csv,
    network_gexf,
    network_graphml,
    play_info,
    play_metrics,
    play_spoken_text,
    play_spoken_text_by_character,
    play_stage_directions,
    play_stage_directions_with_speakers,
    play_tei,
    play_txt,
    plays_with_character,
    relations_csv,
    relations_gexf,
    relations_graphml,
    resolve_id,
)
from pydracor_base.api.wikidata import wikidata_author_info, wikidata_mixnmatch
from pydracor_base.models import Character
from pydracor_base.models import Corpus as CorpusModel
from pydracor_base.models import (
    CorpusInCorpora,
    DtsEntrypoint,
    GetDtsCollectionNav,
    Info,
    ListCorporaInclude,
)
from pydracor_base.models import Play as PlayModel
from pydracor_base.models import (
    PlayMetadata,
    PlayMetrics,
    PlaySpokenTextSex,
    PlayWithWikidataCharacter,
    SpokenTextByCharacter,
)

DEFAULT_HOST = "https://dracor.org/api/v1"


class DraCorAPIError(Exception):
    """
    Exception raised when the DraCor API returns an error response.

    Attributes:
        status_code: HTTP status code of the response, if any.
        content: Body of the response, if any.
    """

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        content: Optional[bytes] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.content = content


class NotFound(DraCorAPIError):
    """
    Exception raised when the DraCor API returns 404 Not Found.
    """
    pass

class BadRequest(DraCorAPIError):
    """
    Exception raised when the DraCor API returns 400 Bad Request.
    """
    pass

class CorpusNotFound(NotFound):
    """
    Exception raised when a specified corpus is not found in the DraCor API.
    """
    pass

class PlayNotFound(NotFound):
    """
    Exception raised when a specified play is not found in the DraCor API.
    """
    pass

class InvalidParameterCombination(BadRequest):
    """
    Exception raised when an invalid combination of parameters is provided
    for a an API call.
    """
    pass

class IncludeType(str, Enum):
    """
    Enumeration for specifying additional metadata to include in API responses.

    Attributes:
        metrics: Include metrics data in the response.
    """
    metrics = "metrics"

class DownloadFormat(str, Enum):
    """
    DownloadFormat is an enumeration that represents the available formats
    for downloading data. Each member of the enumeration corresponds to a
    specific file format:

    - `csv`: Comma-Separated Values format, commonly used for tabular data.
    - `gexf`: Graph Exchange XML Format, used for representing graph structures.
    - `graphml`: Graph Markup Language, another format for representing graph structures.

    This enumeration can be used to specify the desired format when interacting
    with APIs or other systems that support multiple download formats.
    """
    csv = "csv"
    gexf = "gexf"
    graphml = "graphml"


_NETWORK_ENDPOINTS = {
    DownloadFormat.csv: network_csv,
    DownloadFormat.gexf: network_gexf,
    DownloadFormat.graphml: network_graphml,
}

_RELATIONS_ENDPOINTS = {
    DownloadFormat.csv: relations_csv,
    DownloadFormat.gexf: relations_gexf,
    DownloadFormat.graphml: relations_graphml,
}


def _make_client(host: Optional[str], client: Optional[Client]) -> Client:
    """
    Returns the given client, or a new client for host (default: dracor.org).
    """
    if client is not None:
        return client
    return Client(base_url=host or DEFAULT_HOST)


def _call(client: Client, endpoint: ModuleType, *args: Any, **kwargs: Any) -> Any:
    """
    Calls an endpoint module of pydracor_base and returns the parsed response.
    Keyword arguments that are None are left out of the request.
    Raises:
        NotFound: If the API returns 404.
        BadRequest: If the API returns 400.
        DraCorAPIError: If the API returns another error status.
    """
    kwargs = {key: value for key, value in kwargs.items() if value is not None}
    response = endpoint.sync_detailed(*args, client=client, **kwargs)
    status = response.status_code
    if status < 400:
        return response.parsed

    text = response.content.decode("utf-8", errors="replace").strip()
    message = f"The DraCor API returned {status.value} {status.phrase}"
    if text:
        message += f": {text[:500]}"
    if status == 404:
        raise NotFound(message, status.value, response.content)
    if status == 400:
        raise BadRequest(message, status.value, response.content)
    raise DraCorAPIError(message, status.value, response.content)


class DraCorAPI:
    """
    A wrapper class for interacting with the DraCor API.
    This class provides methods to retrieve information about corpora, plays, and characters
    from the DraCor API. It is used to created Corpus and Play instances.
    Attributes:
    """

    def __init__(self, host: Optional[str] = None, *, client: Optional[Client] = None) -> None:
        """
        Initializes the DraCorAPI instance with an optional host URL or client.
        Args:
            host (str): An optional host URL, can e.g. be set to localhost or staging.
                Defaults to https://dracor.org/api/v1.
            client (Client): An optional pydracor_base client to use for requests.
        """
        self._client = _make_client(host, client)

    def get_info(self) -> Info:
        """
        Retrieves general information about the DraCor API.
        Returns:
            Info: Information about the API.
        """
        return _call(self._client, api_info)

    def get_corpora(self, include: Optional[IncludeType]=None) -> List[CorpusInCorpora]:
        """
        Retrieves a list of available corpora. Optionally includes additional metadata.
        Returns:
            List[CorpusInCorpora]: Metadata for the corpora in DraCor.
        """
        return _call(
            self._client, list_corpora,
            include=ListCorporaInclude(include) if include else None
        )

    def get_corpus(self, name: str) -> Corpus:
        """
        Creates an instance of Corpus by its name.
        Args:
            name (str): corpus name, must be available in DraCor.
        Returns:
            Corpus: Instance of the Corpus class.
        Raises:
            CorpusNotFound: If the specified corpus name is not valid.
        """
        try:
            corpus = _call(self._client, list_corpus_content, name)
        except NotFound as e:
            raise CorpusNotFound(
                f"The name {name} is not a valid corpus name", e.status_code, e.content
            ) from e
        return Corpus._from_model(self._client, corpus)

    def get_play(self, corpus_name: str, play_name: str) -> Play:
        """
        Creates an instance of Play by the corpus name and the play name.
        Args:
            corpus_name (str): name of the corpus, must be available in DraCor.
            play_name (str): name of the play, must be available in the DraCor corpus of corpus_name.
        Returns:
            Play: Instance of the Play class.
        Raises:
            PlayNotFound: If the specified play name is not valid within the given corpus.
        """
        try:
            play = _call(self._client, play_info, corpus_name, play_name)
        except NotFound as e:
            raise PlayNotFound(
                f"The play name {play_name} is not a valid play name in corpus {corpus_name}",
                e.status_code, e.content
            ) from e
        return Play._from_model(self._client, play)

    def get_resolve_play_id(self, dracor_play_id: str) -> None:
        """
        Resolves a DraCor play ID and redirects to the play URL.
        Args:
            dracor_play_id (str): ID of a play in DraCor.
        Returns:
            None
        """
        return _call(self._client, resolve_id, dracor_play_id)

    def get_plays_with_character_by_id(
        self, wikidata_id: str
    ) -> List[PlayWithWikidataCharacter]:
        """
        Retrieves a list of plays that include a character with the specified Wikidata ID.
        Args:
            wikidata_id: Wikidata ID of a character.
        Returns:
            List[PlayWithWikidataCharacter]: List of information about the plays including the character.
        """
        return _call(self._client, plays_with_character, wikidata_id)


class Corpus(CorpusModel):
    """
    Represents a DraCor corpus, extending the CorpusModel class and wrapping functionality
    for interacting the corpus' data through the DraCor API.

    Attributes:
        _client (Client): The pydracor_base client used to interact with the API.
    """
    _client: Client

    @classmethod
    def _from_model(cls, client: Client, corpus_model: CorpusModel) -> Corpus:
        """
        Creates a Corpus instance from the given client and corpus model.
        Args:
            client (Client): The client used to fetch corpus data.
            corpus_model (CorpusModel): The base corpus model containing initial data.
        """
        corpus = cls.from_dict(corpus_model.to_dict())
        corpus._client = client
        return corpus

    def get_metadata(self) -> List[PlayMetadata]:
        """
        Retrieves metadata for all plays in the corpus.
        Returns:
            List[PlayMetadata]: Metadata for the plays in the corpus.
        """
        return _call(self._client, corpus_metadata, self.name)

    def get_metadata_csv(self) -> str:
        """
        Retrieves metadata for all plays in the corpus in CSV format.
        Returns:
            str: Metadata for the plays in the corpus in CSV format.
        """
        return _call(self._client, corpus_metadata_csv_endpoint, self.name)

    def get_play(self, play_name: str) -> Optional[Play]:
        """
        Creates a play instance whith the corpus name and the play name.
            Raises a PlayNotFound exception if the play name is not valid.
        Returns
            Play: An instance of the class Play.
        """
        if play_name not in [play.name for play in self.plays]:
            raise PlayNotFound(f"The play name {play_name} is not a valid play name in corpus {self.name}.")
        play = _call(self._client, play_info, self.name, play_name)
        return Play._from_model(self._client, play)


class Play(PlayModel):
    """
    A class representing a play, extending the PlayModel class and wrapping methods
    to interact with the play's data through the DraCor API.
    Attributes:
        _client (Client): The pydracor_base client used to fetch data related to the play.
    """
    _client: Client

    @classmethod
    def _from_model(cls, client: Client, play_model: PlayModel) -> Play:
        """
        Creates a Play instance from the given client and play model.
        Args:
            client (Client): The client used to fetch play data.
            play_model (PlayModel): The base play model containing initial data.
        """
        play = cls.from_dict(play_model.to_dict())
        play._client = client
        return play

    def get_metrics(self) -> PlayMetrics:
        """
        Retrieve metrics for the play.
        Returns:
            PlayMetrics: Metrics data for the play.
        """
        return _call(self._client, play_metrics, self.corpus, self.name)

    def get_tei(self) -> str:
        """
        Retrieve the TEI-XML representation of the play.
        Returns:
            str: The TEI-XML representation of the play.
        """
        return _call(self._client, play_tei, self.corpus, self.name)

    def get_txt(self) -> str:
        """
        Retrieve the plain text representation of the play.
        Returns:
            str: The plain text representation of the play.
        """
        return _call(self._client, play_txt, self.corpus, self.name)

    def get_characters(self) -> List[Character]:
        """
        Retrieve the list of characters in the play.
        Returns:
            List[Character]: A list of characters in the play.
        """
        return _call(self._client, get_characters, self.corpus, self.name)

    def get_characters_csv(self) -> str:
        """
        Retrieve the list of characters in the play as a CSV string.
        Returns:
            str: A CSV string containing the characters in the play.
        """
        return _call(self._client, get_characters_csv, self.corpus, self.name)

    def get_networkdata(self, download_format: DownloadFormat) -> str:
        """
        Retrieve network data for the play in the specified format.
        Args:
            download_format (DownloadFormat): The format in which to download the network data.
        Returns:
            str: The network data in the specified format.
        Raises:
            ValueError: If the specified download format is invalid.
        """
        endpoint = _NETWORK_ENDPOINTS.get(download_format)
        if endpoint is None:
            raise ValueError(f"The download_format {download_format} is invalid. It must be one of: {', '.join([df.value for df in DownloadFormat])}")
        return _call(self._client, endpoint, self.corpus, self.name)

    def get_relations(self, download_format: DownloadFormat) -> str:
        """
        Retrieve relations data for the play in the specified format.
        Args:
            download_format (DownloadFormat): The format in which to download the relations data.
        Returns:
            str: The relations data in the specified format.
        Raises:
            ValueError: If the specified download format is invalid.
        """
        endpoint = _RELATIONS_ENDPOINTS.get(download_format)
        if endpoint is None:
            raise ValueError(f"The download_format {download_format} is invalid. It must be one of: {', '.join([df.value for df in DownloadFormat])}")
        return _call(self._client, endpoint, self.corpus, self.name)

    def get_spoken_text(
        self,
        sex: Optional[str] = None,
        role: Optional[str] = None,
        relation: Optional[str] = None,
        relation_active: Optional[str] = None,
        relation_passive: Optional[str] = None
    ) -> str:
        """
        Retrieve the spoken text in the play, optionally filtered by various parameters.
        Args:
            sex (Optional[str]): Filter by the sex of the speaker (MALE, FEMALE or UNKNOWN).
            role (Optional[str]): Filter by the role of the speaker.
            relation (Optional[str]): Filter by the relation of the speaker.
            relation_active (Optional[str]): Filter by the active relation of the speaker.
            relation_passive (Optional[str]): Filter by the passive relation of the speaker.
        Returns:
            str: The spoken text in the play, filtered by the specified parameters.
        Raises:
            ValueError: If the specified sex is invalid.
        """
        return _call(
            self._client, play_spoken_text, self.corpus, self.name,
            sex=PlaySpokenTextSex(sex.upper()) if sex else None,
            role=role,
            relation=relation,
            relation_active=relation_active,
            relation_passive=relation_passive,
        )

    def get_spoken_text_by_character(self) -> List[SpokenTextByCharacter]:
        """
        Retrieve the spoken text in the play grouped by character.
        Returns:
            List[SpokenTextByCharacter]: A list of spoken text grouped by character.
        """
        return _call(self._client, play_spoken_text_by_character, self.corpus, self.name)

    def get_stage_directions(self) -> str:
        """
        Retrieve the stage directions in the play.
        Returns:
            str: The stage directions in the play.
        """
        return _call(self._client, play_stage_directions, self.corpus, self.name)

    def get_stage_directions_with_speakers(self) -> str:
        """
        Retrieve the stage directions and the spoken text of the play.
        Returns:
            str: The stage directions and spoken text of the play.
        """
        return _call(self._client, play_stage_directions_with_speakers, self.corpus, self.name)


class Wikidata:
    """
    A wrapper class for interacting with DraCor Wikidata endpoints.

    This class provides methods to retrieve information about authors and
    access Mix'n'Match data from Wikidata.

    Attributes:
        _client (Client): The pydracor_base client used to interact with the API.
    """

    def __init__(self, host: Optional[str] = None, *, client: Optional[Client] = None) -> None:
        """
        Initializes the Wikidata wrapper with an optional host URL or client.
        Args:
            host (str): An optional host URL. Defaults to https://dracor.org/api/v1.
            client (Client): An optional pydracor_base client to use for requests.
        """
        self._client = _make_client(host, client)

    def get_author_info(self, wikidata_id: str) -> dict:
        """
        Retrieves information about an author from Wikidata using their Wikidata ID.
        Returns:
            dict: Author information provided by Wikidata.
        """
        return _call(self._client, wikidata_author_info, wikidata_id).to_dict()

    def get_mixnmatch(self) -> str:
        """
        Retrieves Mix'n'Match data from Wikidata, matching the DraCor plays to
        Wikidata IDs.
        Returns:
            str: Matches of the DraCor plays to Wikidata IDs.
        """
        return _call(self._client, wikidata_mixnmatch)

class DTS:
    """
    A wrapper class for interacting with DraCor DTS (Document Type Services) endpoints.

    This class provides methods to retrieve DTS entry points, collections, navigation,
    and document data from the API.

    Attributes:
        _client (Client): The pydracor_base client used to interact with the API.
    """

    def __init__(self, host: Optional[str] = None, *, client: Optional[Client] = None) -> None:
        """
        Initializes the DTS wrapper with an optional host URL or client.

        Args:
            host: An optional host URL. Defaults to https://dracor.org/api/v1.
            client: An optional pydracor_base client to use for requests.
        """
        self._client = _make_client(host, client)

    def get_dts(self) -> DtsEntrypoint:
        """
        Retrieves the DTS entry point from the API.

        Returns:
            DtsEntrypoint: The entry point data for the DTS API.
        """
        return _call(self._client, dts_entrypoint)

    def get_collection(self,
                       collection_id: str,
                       nav: Optional[str] = None
                       ) -> dict:
        """
        Retrieves a specific DTS collection by its ID.

        Args:
            collection_id (str): The ID of the collection to retrieve.
            nav (Optional[str]): An optional navigation parameter ('children' or 'parents').

        Returns:
            dict: The collection data.
        """
        result = _call(
            self._client, get_dts_collection,
            id=collection_id,
            nav=GetDtsCollectionNav(nav) if nav else None,
        )
        return result.to_dict()

    def get_navigation(self,
                       resource: str,
                       reference: Optional[str] = None,
                       start: Optional[str] = None,
                       end: Optional[str] = None
                       ) -> dict:
        """
        Retrieves navigation data for a specific resource. Either the reference can be
        provided OR the start and end parameter.

        Args:
            resource (str): The resource ID to retrieve navigation data for.
            reference (Optional[str]): An optional reference parameter.
            start (Optional[str]): An optional start parameter for range-based navigation.
            end (Optional[str]): An optional end parameter for range-based navigation.

        Returns:
            dict: The navigation data.

        Raises:
            InvalidParameterCombination: If both 'reference' and 'start'/'end' are used together.
        """
        try:
            result = _call(
                self._client, get_dts_navigation,
                resource=resource, ref=reference, start=start, end=end
            )
        except BadRequest as e:
            raise InvalidParameterCombination(
                "Either use the parameter 'reference' or the parameters 'start' and 'end'. "
                "The use of both is not allowed.",
                e.status_code, e.content
            ) from e
        return result.to_dict()

    def get_document(self,
                     resource: str,
                     reference: Optional[str] = None,
                     start: Optional[str] = None,
                     end: Optional[str] = None
                    ) -> str:
        """
        Retrieves document data for a specific resource. Either the reference can be
        provided OR the start and end parameter.

        Args:
            resource (str): The resource ID to retrieve document data for.
            reference (Optional[str]): An optional reference parameter.
            start (Optional[str]): An optional start parameter for range-based retrieval.
            end (Optional[str]): An optional end parameter for range-based retrieval.

        Returns:
            str: The document data.

        Raises:
            InvalidParameterCombination: If both 'reference' and 'start'/'end' are used together.
        """
        try:
            result = _call(
                self._client, get_dts_document,
                resource=resource, ref=reference, start=start, end=end
            )
        except BadRequest as e:
            raise InvalidParameterCombination(
                "Either use the parameter 'reference' or the parameters 'start' and 'end'. "
                "The use of both is not allowed.",
                e.status_code, e.content
            ) from e
        return result
