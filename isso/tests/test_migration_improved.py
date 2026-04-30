# -*- encoding: utf-8 -*-

import tempfile
import pytest

from os.path import join, dirname

from isso import config
from isso.db import SQLite3
from isso.migrate import Disqus, WordPress, Generic

conf = config.new({"general": {"dbpath": "/dev/null", "max-age": "1h"}})


class TestDuplicateImport:
    """Test that importing the same file twice does not create duplicate comments."""

    def test_disqus_duplicate_import(self):
        """Test Disqus duplicate import detection."""
        xml = join(dirname(__file__), "disqus.xml")
        xxx = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(xxx.name, conf)

        Disqus(db, xml, empty_id=True).migrate()
        count_after_first = len(db.execute("SELECT id FROM comments").fetchall())

        Disqus(db, xml, empty_id=True).migrate()
        count_after_second = len(db.execute("SELECT id FROM comments").fetchall())

        assert count_after_first == count_after_second, "Duplicate comments created on second import"
        assert count_after_first == 5, f"Expected 5 comments, got {count_after_first}"

    def test_wordpress_duplicate_import(self):
        """Test WordPress duplicate import detection."""
        xml = join(dirname(__file__), "wordpress.xml")
        xxx = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(xxx.name, conf)

        WordPress(db, xml).migrate()
        count_after_first = len(db.execute("SELECT id FROM comments").fetchall())

        WordPress(db, xml).migrate()
        count_after_second = len(db.execute("SELECT id FROM comments").fetchall())

        assert count_after_first == count_after_second, "Duplicate comments created on second import"
        assert count_after_first == 8, f"Expected 8 comments, got {count_after_first}"

    def test_generic_duplicate_import(self):
        """Test Generic duplicate import detection."""
        filepath = join(dirname(__file__), "generic.json")
        tempf = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(tempf.name, conf)

        Generic(db, filepath).migrate()
        count_after_first = len(db.execute("SELECT id FROM comments").fetchall())

        Generic(db, filepath).migrate()
        count_after_second = len(db.execute("SELECT id FROM comments").fetchall())

        assert count_after_first == count_after_second, "Duplicate comments created on second import"
        assert count_after_first == 2, f"Expected 2 comments, got {count_after_first}"


class TestOrphanHandling:
    """Test that orphan comments (with missing parent) are not imported."""

    def test_disqus_orphan_not_imported(self):
        """Test that Disqus comments with missing parent thread are not imported.
        
        The original disqus.xml has a post (dsq:id="6") that references thread dsq:id="1337",
        but that thread does not exist in the XML. This comment should not be imported.
        """
        xml = join(dirname(__file__), "disqus.xml")
        xxx = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(xxx.name, conf)
        Disqus(db, xml, empty_id=True).migrate()

        comments = db.execute("SELECT id FROM comments").fetchall()
        assert len(comments) == 5, f"Expected 5 comments, got {len(comments)}"

        orphan_comment = db.execute(
            "SELECT id FROM comments WHERE author = ?", ("where am I?",)
        ).fetchone()
        assert orphan_comment is None, "Orphan comment was incorrectly imported"

    def test_wordpress_orphan_not_imported(self):
        """Test that WordPress comments with missing parent are marked as orphan and not imported.
        
        When a comment references a parent that is not in the current batch
        and not in the database (via import_mappings), it will be marked
        as orphan and not imported.
        """
        xml = join(dirname(__file__), "wordpress_orphan_test.xml")
        xxx = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(xxx.name, conf)
        importer = WordPress(db, xml)
        importer.migrate()

        comments = db.execute("SELECT id FROM comments").fetchall()
        assert len(comments) == 2, f"Expected 2 comments (parent + valid child), got {len(comments)}"

        orphan_comment = db.execute(
            "SELECT id FROM comments WHERE author = ?", ("Orphan Author",)
        ).fetchone()
        assert orphan_comment is None, "Orphan comment should not be imported"

        assert len(importer.orphans) == 1, f"Expected 1 orphan tracked, got {len(importer.orphans)}"


class TestFieldIntegrity:
    """Test that author, email, and created fields are preserved during import."""

    def test_disqus_field_integrity(self):
        """Test that Disqus imports preserve all fields."""
        xml = join(dirname(__file__), "disqus.xml")
        xxx = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(xxx.name, conf)
        Disqus(db, xml, empty_id=True).migrate()

        comment = db.comments.get(1)
        assert comment["author"] == "peter", f"Author mismatch: expected 'peter', got '{comment['author']}'"
        assert comment["email"] == "foo@bar.com", f"Email mismatch: expected 'foo@bar.com', got '{comment['email']}'"
        assert comment["created"] is not None, "Created timestamp is None"
        assert comment["remote_addr"] == "127.0.0.0", f"Remote addr mismatch"

    def test_wordpress_field_integrity(self):
        """Test that WordPress imports preserve all fields."""
        xml = join(dirname(__file__), "wordpress.xml")
        xxx = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(xxx.name, conf)
        WordPress(db, xml).migrate()

        comment = db.comments.get(1)
        assert comment["author"] == "Ohai", f"Author mismatch: expected 'Ohai', got '{comment['author']}'"
        assert comment["email"] == "test@example.org", f"Email mismatch: expected 'test@example.org', got '{comment['email']}'"
        assert comment["created"] is not None, "Created timestamp is None"
        assert comment["remote_addr"] == "82.119.20.0", f"Remote addr mismatch"

    def test_generic_field_integrity(self):
        """Test that Generic imports preserve all fields."""
        filepath = join(dirname(__file__), "generic.json")
        tempf = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(tempf.name, conf)
        Generic(db, filepath).migrate()

        comment = db.comments.get(1)
        assert comment["author"] == "texas holdem", f"Author mismatch"
        assert comment["email"] == "", f"Email mismatch: expected empty string"
        assert comment["created"] is not None, "Created timestamp is None"
        assert comment["website"] == "http://www.tigerspice.com", f"Website mismatch"

        comment2 = db.comments.get(2)
        assert comment2["author"] == "Richard Crinshaw", f"Author mismatch"
        assert comment2["email"] == "105421439@87750645.com", f"Email mismatch"


class TestParentChildRelationship:
    """Test that parent-child relationships are correctly maintained."""

    def test_disqus_parent_child_relationship(self):
        """Test that Disqus parent-child relationships are preserved."""
        xml = join(dirname(__file__), "disqus.xml")
        xxx = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(xxx.name, conf)
        Disqus(db, xml, empty_id=True).migrate()

        parent = db.comments.get(1)
        child = db.comments.get(3)

        assert child["parent"] == parent["id"], "Parent-child relationship not preserved"

    def test_wordpress_parent_child_relationship(self):
        """Test that WordPress parent-child relationships are preserved."""
        xml = join(dirname(__file__), "wordpress.xml")
        xxx = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(xxx.name, conf)
        WordPress(db, xml).migrate()

        parent = db.comments.get(2)
        child1 = db.comments.get(3)
        child2 = db.comments.get(4)
        child3 = db.comments.get(5)

        assert child1["parent"] == parent["id"], "Parent-child relationship not preserved for child 1"
        assert child2["parent"] == parent["id"], "Parent-child relationship not preserved for child 2"
        assert child3["parent"] == parent["id"], "Parent-child relationship not preserved for child 3"


class TestIncrementalImport:
    """Test incremental import scenarios with parent-child relationships across batches."""

    def test_disqus_incremental_parent_child(self):
        """Test Disqus incremental import with parent in batch 1 and child in batch 2.
        
        Batch 1 contains only the parent comment (dsq:id="2001").
        Batch 2 contains the parent comment (duplicate) and a new child comment (dsq:id="2002")
        that references the parent.
        
        Expected behavior:
        - After batch 1: 1 comment (parent)
        - After batch 2: 2 comments (parent skipped as duplicate, child imported with correct parent)
        - Child comment should correctly reference the parent's internal ID via import_mappings
        """
        xml1 = join(dirname(__file__), "disqus_parent_child_batch1.xml")
        xml2 = join(dirname(__file__), "disqus_parent_child_batch2.xml")
        xxx = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(xxx.name, conf)

        Disqus(db, xml1, empty_id=True).migrate()
        count_after_first = len(db.execute("SELECT id FROM comments").fetchall())
        assert count_after_first == 1, f"Expected 1 comment after batch 1, got {count_after_first}"

        parent = db.execute(
            "SELECT id FROM comments WHERE author = ?", ("Parent Author",)
        ).fetchone()
        assert parent is not None, "Parent comment not found after batch 1"

        mapping = db.execute(
            "SELECT internal_id FROM import_mappings WHERE source = ? AND external_id = ? AND thread_uri = ?",
            ("disqus", "2001", "/parent-child-test/"),
        ).fetchone()
        assert mapping is not None, "Import mapping not found for parent comment"
        assert mapping[0] == parent[0], "Import mapping internal_id should match parent id"

        Disqus(db, xml2, empty_id=True).migrate()
        count_after_second = len(db.execute("SELECT id FROM comments").fetchall())
        assert count_after_second == 2, f"Expected 2 comments after batch 2, got {count_after_second}"

        child = db.execute(
            "SELECT id, parent FROM comments WHERE author = ?", ("Child Author",)
        ).fetchone()
        assert child is not None, "Child comment not found after batch 2"
        assert child[1] == parent[0], f"Child parent should be {parent[0]}, got {child[1]}"

    def test_wordpress_incremental_parent_child(self):
        """Test WordPress incremental import with parent in batch 1 and child in batch 2.
        
        Batch 1 contains only the parent comment (wp:comment_id="3001").
        Batch 2 contains the parent comment (duplicate) and a new child comment (wp:comment_id="3002")
        that references the parent.
        
        Expected behavior:
        - After batch 1: 1 comment (parent)
        - After batch 2: 2 comments (parent skipped as duplicate, child imported with correct parent)
        - Child comment should correctly reference the parent's internal ID via import_mappings
        """
        xml1 = join(dirname(__file__), "wordpress_parent_child_batch1.xml")
        xml2 = join(dirname(__file__), "wordpress_parent_child_batch2.xml")
        xxx = tempfile.NamedTemporaryFile(delete=False)

        db = SQLite3(xxx.name, conf)

        WordPress(db, xml1).migrate()
        count_after_first = len(db.execute("SELECT id FROM comments").fetchall())
        assert count_after_first == 1, f"Expected 1 comment after batch 1, got {count_after_first}"

        parent = db.execute(
            "SELECT id FROM comments WHERE author = ?", ("Parent Author",)
        ).fetchone()
        assert parent is not None, "Parent comment not found after batch 1"

        mapping = db.execute(
            "SELECT internal_id FROM import_mappings WHERE source = ? AND external_id = ? AND thread_uri = ?",
            ("wordpress", "3001", "/parent-child-test/"),
        ).fetchone()
        assert mapping is not None, "Import mapping not found for parent comment"
        assert mapping[0] == parent[0], "Import mapping internal_id should match parent id"

        WordPress(db, xml2).migrate()
        count_after_second = len(db.execute("SELECT id FROM comments").fetchall())
        assert count_after_second == 2, f"Expected 2 comments after batch 2, got {count_after_second}"

        child = db.execute(
            "SELECT id, parent FROM comments WHERE author = ?", ("Child Author",)
        ).fetchone()
        assert child is not None, "Child comment not found after batch 2"
        assert child[1] == parent[0], f"Child parent should be {parent[0]}, got {child[1]}"