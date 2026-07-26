from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.database import Base

class Collection(Base):
    __tablename__ = "collections"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(100), unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Cascade delete links when collection is deleted
    links = relationship("URLMapping", back_populates="collection", cascade="all, delete-orphan")

class URLMapping(Base):
    __tablename__ = "url_mappings"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    short_code = Column(String(50), unique=True, index=True, nullable=True)
    original_url = Column(String(2083), nullable=False)
    clicks = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    # Collection association
    collection_id = Column(Integer, ForeignKey("collections.id", ondelete="CASCADE"), nullable=True)
    collection = relationship("Collection", back_populates="links")
