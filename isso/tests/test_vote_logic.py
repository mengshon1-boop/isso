# -*- encoding: utf-8 -*-
import json
import sqlite3
import tempfile
import unittest

from isso.db.comments import Comments


class MockDB:
    def __init__(self, path):
        self.path = path

    def execute(self, sql, args=()):
        if isinstance(sql, (list, tuple)):
            sql = " ".join(sql)
        with sqlite3.connect(self.path) as con:
            return con.execute(sql, args)


class TestVoteLogic(unittest.TestCase):
    def setUp(self):
        self.path = tempfile.NamedTemporaryFile(delete=False).name
        self.mock_db = MockDB(self.path)

        with sqlite3.connect(self.path) as con:
            con.execute("""
                CREATE TABLE threads (
                    id INTEGER PRIMARY KEY,
                    uri VARCHAR,
                    title VARCHAR
                )
            """)
            con.execute("""
                CREATE TABLE comments (
                    tid REFERENCES threads(id),
                    id INTEGER PRIMARY KEY,
                    parent INTEGER,
                    created FLOAT NOT NULL,
                    modified FLOAT,
                    mode INTEGER,
                    remote_addr VARCHAR,
                    text VARCHAR NOT NULL,
                    author VARCHAR,
                    email VARCHAR,
                    website VARCHAR,
                    likes INTEGER DEFAULT 0,
                    dislikes INTEGER DEFAULT 0,
                    voters BLOB NOT NULL,
                    notification INTEGER DEFAULT 0
                )
            """)
            con.execute("INSERT INTO threads (uri, title) VALUES (?, ?)", ("/test/", "Test Thread"))
            con.commit()

        self.comments = Comments(self.mock_db)

    def _create_comment(self, mode=1, remote_addr="127.0.0.0"):
        with sqlite3.connect(self.path) as con:
            initial_voters = json.dumps({remote_addr: 0})
            con.execute("""
                INSERT INTO comments (
                    tid, parent, created, modified, mode, remote_addr,
                    text, author, email, website, likes, dislikes, voters, notification
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                1, None, 1000000.0, None, mode, remote_addr,
                "Test comment", "Author", "email@test.com", None,
                0, 0, initial_voters, 0
            ))
            con.commit()
            return con.execute("SELECT last_insert_rowid()").fetchone()[0]

    def test_new_comment_has_zero_likes(self):
        comment_id = self._create_comment()
        comment = self.comments.get(comment_id)
        self.assertEqual(comment["likes"], 0)
        self.assertEqual(comment["dislikes"], 0)

    def test_single_like(self):
        comment_id = self._create_comment()
        result = self.comments.vote(True, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 1)
        self.assertEqual(result["dislikes"], 0)

    def test_single_dislike(self):
        comment_id = self._create_comment()
        result = self.comments.vote(False, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 0)
        self.assertEqual(result["dislikes"], 1)

    def test_duplicate_like_denied(self):
        comment_id = self._create_comment()
        result = self.comments.vote(True, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 1)
        self.assertEqual(result["dislikes"], 0)

        result = self.comments.vote(True, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 1)
        self.assertEqual(result["dislikes"], 0)
        self.assertIn("message", result)

    def test_duplicate_dislike_denied(self):
        comment_id = self._create_comment()
        result = self.comments.vote(False, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 0)
        self.assertEqual(result["dislikes"], 1)

        result = self.comments.vote(False, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 0)
        self.assertEqual(result["dislikes"], 1)
        self.assertIn("message", result)

    def test_change_vote_from_like_to_dislike(self):
        comment_id = self._create_comment()
        result = self.comments.vote(True, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 1)
        self.assertEqual(result["dislikes"], 0)

        result = self.comments.vote(False, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 0)
        self.assertEqual(result["dislikes"], 1)

    def test_change_vote_from_dislike_to_like(self):
        comment_id = self._create_comment()
        result = self.comments.vote(False, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 0)
        self.assertEqual(result["dislikes"], 1)

        result = self.comments.vote(True, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 1)
        self.assertEqual(result["dislikes"], 0)

    def test_vote_on_deleted_comment_denied(self):
        comment_id = self._create_comment(mode=4)
        result = self.comments.vote(True, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 0)
        self.assertEqual(result["dislikes"], 0)
        self.assertIn("message", result)

        result = self.comments.vote(False, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 0)
        self.assertEqual(result["dislikes"], 0)
        self.assertIn("message", result)

    def test_vote_on_pending_comment_denied(self):
        comment_id = self._create_comment(mode=2)
        result = self.comments.vote(True, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 0)
        self.assertEqual(result["dislikes"], 0)
        self.assertIn("message", result)

    def test_author_cannot_like_own_comment(self):
        comment_id = self._create_comment(remote_addr="127.0.0.0")
        result = self.comments.vote(True, comment_id, "127.0.0.0")
        self.assertEqual(result["likes"], 0)
        self.assertEqual(result["dislikes"], 0)
        self.assertIn("message", result)

    def test_author_cannot_dislike_own_comment(self):
        comment_id = self._create_comment(remote_addr="127.0.0.0")
        result = self.comments.vote(False, comment_id, "127.0.0.0")
        self.assertEqual(result["likes"], 0)
        self.assertEqual(result["dislikes"], 0)
        self.assertIn("message", result)

    def test_multiple_votes_from_different_ips(self):
        comment_id = self._create_comment()
        for i in range(5):
            result = self.comments.vote(True, comment_id, f"1.2.{i}.4")
            self.assertEqual(result["likes"], i + 1)
            self.assertEqual(result["dislikes"], 0)

        for i in range(5, 10):
            result = self.comments.vote(False, comment_id, f"1.2.{i}.4")
            self.assertEqual(result["likes"], 5)
            self.assertEqual(result["dislikes"], i - 4)

    def test_change_vote_multiple_times(self):
        comment_id = self._create_comment()
        result = self.comments.vote(True, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 1)
        self.assertEqual(result["dislikes"], 0)

        result = self.comments.vote(False, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 0)
        self.assertEqual(result["dislikes"], 1)

        result = self.comments.vote(True, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 1)
        self.assertEqual(result["dislikes"], 0)

        result = self.comments.vote(True, comment_id, "1.2.3.4")
        self.assertEqual(result["likes"], 1)
        self.assertEqual(result["dislikes"], 0)
        self.assertIn("message", result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
