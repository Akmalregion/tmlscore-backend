"""Category Pydantic schemas for the /categories endpoints.

Categories are either platform-defined (``is_system``) or created by a user.
System categories are shared by every user; user-defined ones are private.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

# The only two taxonomies a category may belong to.
VALID_CATEGORY_TYPES = ("income", "expense")


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    category_type: str = Field(..., min_length=1, max_length=20)
    icon: str | None = Field(default=None, max_length=100)
    color: str | None = Field(default=None, max_length=20)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    category_type: str | None = Field(default=None, min_length=1, max_length=20)
    icon: str | None = Field(default=None, max_length=100)
    color: str | None = Field(default=None, max_length=20)


class CategoryRead(BaseModel):
    id: int
    name: str
    category_type: str
    icon: str | None = None
    color: str | None = None
    is_system: bool = False
    user_id: int | None = None
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class CategoryList(BaseModel):
    total: int
    items: list[CategoryRead]
