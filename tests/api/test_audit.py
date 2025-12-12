# ruff: noqa
# fmt: off
# flake8: noqa

# mypy: ignore-errors

from unittest.mock import MagicMock, patch

from sqlmodel import Field, SQLModel

from src.app.core.audit import audit_listener, get_object_dict
from src.app.modules.posts.models import Post

class MockModel(SQLModel):
    __tablename__ = "mock_table" # Define on class
    id: int = Field(default=1, primary_key=True)

target = MockModel()


def test_get_object_dict() -> None:
    """Test object serialization helper."""
    p = Post(title="Test", slug="test")
    data = get_object_dict(p)
    assert data["title"] == "Test"


def test_audit_listener_logic() -> None:
    """
    Test the listener logic without a real DB event loop.
    We verify it inspects objects and creates AuditLog entries in the session.
    """
    session = MagicMock()

    # Mock Models properly
    # We can use the real Post model, but avoid touching class-level attributes on instances
    
    new_obj = Post(id="123", title="New")
    dirty_obj = Post(id="456", title="Dirty")
    
    # Configure Session State
    session.new = [new_obj]
    session.dirty = [dirty_obj]
    session.deleted = []

    # Mock the SQLAlchemy inspect function used inside audit_listener
    # We need to patch where it is imported in audit.py
    with patch("src.app.core.audit.inspect") as mock_ins:
        # Setup inspect(obj).attrs
        mock_ins_obj = MagicMock()
        mock_ins_obj.attrs = {} # Empty dict implies no changes for simple test
        mock_ins.return_value = mock_ins_obj
        
        audit_listener(session, None, None)

    assert session.add.called
