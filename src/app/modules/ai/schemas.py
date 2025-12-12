from typing import List
from uuid import UUID

from pydantic import BaseModel


class TagSuggestion(BaseModel):
    """
    A suggested taxonomy term based on semantic similarity.

    Attributes
    ----------
    id : UUID
        The term ID.
    name : str
        The term name.
    score : float
        Similarity score.
    """

    id: UUID
    name: str
    score: float


class LinkSuggestion(BaseModel):
    """
    A suggested internal article to link to.

    Attributes
    ----------
    id : UUID
        The post ID.
    title : str
        The post title.
    slug : str
        The post slug.
    score : float
        Similarity score.
    """

    id: UUID
    title: str
    slug: str
    score: float


class SEOAnalysisResult(BaseModel):
    """
    Structured output from the LLM SEO Guard.

    Attributes
    ----------
    score : int
        SEO quality score (0-100).
    summary : str
        Brief summary of the analysis.
    suggestions : List[str]
        Actionable improvement suggestions.
    optimized_titles : List[str]
        Alternative title suggestions.
    seo_description : str
        Suggested meta description.
    """

    score: int
    summary: str
    suggestions: List[str]
    optimized_titles: List[str]
    seo_description: str
