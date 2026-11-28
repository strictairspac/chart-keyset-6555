from sqlalchemy import BigInteger, Column, Date, Index, Integer, String, Table

from .base import metadata


register = Table(
    "chart_notice_register", metadata,
    Column("scope", String(64), primary_key=True),
    Column("seq", Integer, primary_key=True),
    Column("issue_date", Date, nullable=False),
    Column("chart", String(24), nullable=False),
    Column("notice", String(140), nullable=False),
    Column("revokes", Integer, nullable=True),
    Column("content_hash", String(64), nullable=False),
    Column("recorded_at", BigInteger, nullable=False),
    Index("register_seek", "scope", "issue_date", "seq"),
)
