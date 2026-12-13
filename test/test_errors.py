#!/usr/bin/env python

import unittest

import httpx2
from pydracor_base import Client

from pydracor import DraCorAPI, DraCorAPIError, NotFound, BadRequest, CorpusNotFound


def mock_client(status_code, content=b"", requests=None):
    """
    Returns a client whose requests all get a response with the given status.
    """
    def handler(request):
        if requests is not None:
            requests.append(request)
        return httpx2.Response(status_code, content=content)

    return Client(
        base_url="http://dracor.test/api/v1",
        httpx_args={"transport": httpx2.MockTransport(handler)},
    )


# These tests do not need a running DraCor API.
class TestErrors(unittest.TestCase):

    def test_not_found(self):
        dracor = DraCorAPI(client=mock_client(404, b'{"error": "not found"}'))
        with self.assertRaises(CorpusNotFound) as context:
            dracor.get_corpus("testy")
        self.assertIsInstance(context.exception, NotFound)
        self.assertEqual(context.exception.status_code, 404)
        self.assertEqual(context.exception.content, b'{"error": "not found"}')

    def test_bad_request(self):
        dracor = DraCorAPI(client=mock_client(400, b'{"error": "invalid value"}'))
        with self.assertRaises(BadRequest) as context:
            dracor.get_plays_with_character_by_id("x")
        self.assertIn("invalid value", str(context.exception))

    def test_other_error(self):
        dracor = DraCorAPI(client=mock_client(500))
        with self.assertRaises(DraCorAPIError) as context:
            dracor.get_info()
        self.assertNotIsInstance(context.exception, (NotFound, BadRequest))
        self.assertEqual(context.exception.status_code, 500)

    def test_omits_unset_parameters(self):
        requests = []
        dracor = DraCorAPI(client=mock_client(200, b"[]", requests))
        dracor.get_corpora()
        dracor.get_corpora(include="metrics")
        self.assertEqual(requests[0].url.query, b"")
        self.assertEqual(requests[1].url.query, b"include=metrics")


if __name__ == "__main__":
    unittest.main()
