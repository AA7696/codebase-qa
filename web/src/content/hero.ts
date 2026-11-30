/**
 * The landing page hero: a real answer from the Step 5 evaluation run (row 10 of
 * data/answers_final.json), shown word for word, with the code it cites.
 * The code lines were copied by a script from requests at commit 3c7baaa0
 * (src/requests/models.py), not retyped. Do not edit by hand.
 */

export const hero = {
  question: "What does Response.ok check?",
  answer: "Response.ok returns True when the response status_code is less than 400 and False otherwise [1]. Internally it calls self.raise_for_status(); if that raises HTTPError ok returns False, otherwise it returns True [1]. It's explicitly not a check for exactly \"200 OK\" [1].",
  repo: "psf/requests",
  commit: "3c7baaa05ab4aa49cc819ce3a819d260de19c157",
  file: "src/requests/models.py",
  // Chunk [1] in the answer: Response.ok
  citations: { 1: { name: "Response.ok", start: 861, end: 874 } } as Record<number, { name: string; start: number; end: number }>,
  lines: [
  {
    "n": 857,
    "text": "    def __iter__(self) -> Iterator[bytes]:"
  },
  {
    "n": 858,
    "text": "        \"\"\"Allows you to use a response as an iterator.\"\"\""
  },
  {
    "n": 859,
    "text": "        return self.iter_content(128)"
  },
  {
    "n": 860,
    "text": ""
  },
  {
    "n": 861,
    "text": "    @property"
  },
  {
    "n": 862,
    "text": "    def ok(self) -> bool:"
  },
  {
    "n": 863,
    "text": "        \"\"\"Returns True if :attr:`status_code` is less than 400, False if not."
  },
  {
    "n": 864,
    "text": ""
  },
  {
    "n": 865,
    "text": "        This attribute checks if the status code of the response is between"
  },
  {
    "n": 866,
    "text": "        400 and 600 to see if there was a client error or a server error. If"
  },
  {
    "n": 867,
    "text": "        the status code is between 200 and 400, this will return True. This"
  },
  {
    "n": 868,
    "text": "        is **not** a check to see if the response code is ``200 OK``."
  },
  {
    "n": 869,
    "text": "        \"\"\""
  },
  {
    "n": 870,
    "text": "        try:"
  },
  {
    "n": 871,
    "text": "            self.raise_for_status()"
  },
  {
    "n": 872,
    "text": "        except HTTPError:"
  },
  {
    "n": 873,
    "text": "            return False"
  },
  {
    "n": 874,
    "text": "        return True"
  },
  {
    "n": 875,
    "text": ""
  },
  {
    "n": 876,
    "text": "    @property"
  },
  {
    "n": 877,
    "text": "    def is_redirect(self) -> bool:"
  },
  {
    "n": 878,
    "text": "        \"\"\"True if this Response is a well-formed HTTP redirect that could have"
  }
],
};
