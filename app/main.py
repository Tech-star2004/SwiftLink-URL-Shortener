from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, List
import os
import uvicorn
from sqlalchemy.orm import Session
from urllib.parse import urlparse

from app.database import Base, engine, get_db
from app.models import URLMapping, Collection
from app import base62

# Initialize Database tables
Base.metadata.create_all(bind=engine)

# Self-healing schema migration check: ensure collection_id exists
try:
    from sqlalchemy import text
    with engine.connect() as conn:
        conn.execute(text("SELECT collection_id FROM url_mappings LIMIT 1"))
except Exception:
    print("Database Migration: 'collection_id' column is missing in 'url_mappings'. Migrating...")
    try:
        with engine.begin() as conn:
            if engine.url.drivername.startswith("mysql"):
                conn.execute(text("ALTER TABLE url_mappings ADD COLUMN collection_id INT"))
                conn.execute(text("ALTER TABLE url_mappings ADD CONSTRAINT fk_url_mappings_collection FOREIGN KEY (collection_id) REFERENCES collections(id) ON DELETE CASCADE"))
            else:
                conn.execute(text("ALTER TABLE url_mappings ADD COLUMN collection_id INTEGER REFERENCES collections(id) ON DELETE CASCADE"))
        print("Database Migration: Successfully added 'collection_id' column to 'url_mappings'.")
    except Exception as ex:
        print(f"Warning: Schema migration failed: {ex}")


app = FastAPI(
    title="Scalable URL Shortener Service",
    description="A high-performance URL shortener service with a glassmorphic dashboard.",
    version="1.1.0"
)

# Enable CORS for local testing/development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Base URL environment variable config
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")

# Input Schemas
class URLShortenRequest(BaseModel):
    long_url: str
    custom_alias: Optional[str] = Field(None, max_length=50, pattern=r"^[a-zA-Z0-9_-]*$")
    collection_id: Optional[int] = None

class CollectionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)

# Helper to construct full shortened URLs dynamically using BASE_URL
def build_short_url(short_code: str) -> str:
    return f"{BASE_URL}/{short_code}"

# Helper to extract domain context and generate share message
def get_domain_name(url: str) -> str:
    try:
        parsed = urlparse(url)
        netloc = parsed.netloc or parsed.path
        if netloc.startswith("www."):
            netloc = netloc[4:]
        parts = netloc.split(".")
        if len(parts) >= 2:
            # e.g., google.co.uk -> parts is ['google', 'co', 'uk'] -> parts[-3] or parts[-2]
            # simple fallback: take the domain name segment
            domain = parts[-2]
            if domain in ("co", "com", "org", "net", "gov") and len(parts) >= 3:
                domain = parts[-3]
        else:
            domain = parts[0]
        return domain.capitalize()
    except Exception:
        return "the web"

def make_share_message(domain: str, short_url: str) -> str:
    return f"Check out this link on {domain}: {short_url}"

# Collection Endpoints
@app.post("/api/collections", status_code=status.HTTP_201_CREATED)
def create_collection(payload: CollectionCreate, db: Session = Depends(get_db)):
    name_str = payload.name.strip()
    if not name_str:
        raise HTTPException(status_code=400, detail="Collection name cannot be empty.")
    
    # Check if collection name exists
    existing = db.query(Collection).filter(Collection.name == name_str).first()
    if existing:
        raise HTTPException(status_code=400, detail="Collection name already exists.")
        
    collection = Collection(name=name_str)
    db.add(collection)
    db.commit()
    db.refresh(collection)
    return {
        "id": collection.id,
        "name": collection.name,
        "created_at": collection.created_at.isoformat()
    }

@app.get("/api/collections")
def list_collections(db: Session = Depends(get_db)):
    collections = db.query(Collection).order_by(Collection.name.asc()).all()
    result = []
    for col in collections:
        # Count links inside this collection
        link_count = db.query(URLMapping).filter(URLMapping.collection_id == col.id).count()
        result.append({
            "id": col.id,
            "name": col.name,
            "link_count": link_count,
            "created_at": col.created_at.isoformat()
        })
    return result

@app.delete("/api/collections/{collection_id}")
def delete_collection(collection_id: int, db: Session = Depends(get_db)):
    collection = db.query(Collection).filter(Collection.id == collection_id).first()
    if not collection:
        raise HTTPException(status_code=404, detail="Collection not found.")
    
    # Deleting collection triggers cascade delete of URLMapping mappings due to cascade rules in model
    db.delete(collection)
    db.commit()
    return {"detail": "Collection and all its grouped links deleted successfully."}


# URL Mapping Endpoints
@app.post("/api/shorten", status_code=status.HTTP_201_CREATED)
def shorten_url(payload: URLShortenRequest, db: Session = Depends(get_db)):
    url_str = payload.long_url.strip()
    
    if not url_str:
        raise HTTPException(status_code=400, detail="URL cannot be empty.")
        
    # Standardize protocol if missing
    if not url_str.startswith(("http://", "https://")):
        url_str = "https://" + url_str

    # Validate collection if specified
    if payload.collection_id is not None:
        col = db.query(Collection).filter(Collection.id == payload.collection_id).first()
        if not col:
            raise HTTPException(status_code=400, detail="Selected collection folder does not exist.")

    if payload.custom_alias:
        alias = payload.custom_alias.strip()
        if not alias:
            raise HTTPException(status_code=400, detail="Custom alias cannot be empty.")
        
        # Check if alias exists
        existing = db.query(URLMapping).filter(URLMapping.short_code == alias).first()
        if existing:
            raise HTTPException(status_code=400, detail="Custom alias is already in use.")
        
        mapping = URLMapping(original_url=url_str, short_code=alias, collection_id=payload.collection_id)
        db.add(mapping)
        db.commit()
        db.refresh(mapping)
    else:
        # Step 1: Create a placeholder database entry to reserve an auto-increment ID
        mapping = URLMapping(original_url=url_str, collection_id=payload.collection_id)
        db.add(mapping)
        db.commit()
        db.refresh(mapping)
        
        # Step 2: Use the database ID to encode into Base62
        code = base62.encode(mapping.id)
        
        # Step 3: Update the record with the generated short code
        mapping.short_code = code
        db.commit()
        db.refresh(mapping)
        
    short_url = build_short_url(mapping.short_code)
    domain = get_domain_name(mapping.original_url)
    
    col_name = mapping.collection.name if mapping.collection else None
    
    return {
        "id": mapping.id,
        "short_code": mapping.short_code,
        "original_url": mapping.original_url,
        "short_url": short_url,
        "clicks": mapping.clicks,
        "collection_id": mapping.collection_id,
        "collection_name": col_name,
        "share_message": make_share_message(domain, short_url),
        "created_at": mapping.created_at.isoformat()
    }

@app.get("/api/urls")
def get_all_urls(db: Session = Depends(get_db)):
    """
    Returns the list of all saved URL mappings.
    """
    mappings = db.query(URLMapping).order_by(URLMapping.created_at.desc()).all()
    result = []
    for mapping in mappings:
        short_url = build_short_url(mapping.short_code)
        domain = get_domain_name(mapping.original_url)
        col_name = mapping.collection.name if mapping.collection else None
        
        result.append({
            "id": mapping.id,
            "short_code": mapping.short_code,
            "original_url": mapping.original_url,
            "short_url": short_url,
            "clicks": mapping.clicks,
            "collection_id": mapping.collection_id,
            "collection_name": col_name,
            "share_message": make_share_message(domain, short_url),
            "created_at": mapping.created_at.isoformat()
        })
    return result

@app.delete("/api/urls/{short_code}")
def delete_url(short_code: str, db: Session = Depends(get_db)):
    """
    Deletes a shortened URL from the list.
    """
    mapping = db.query(URLMapping).filter(URLMapping.short_code == short_code).first()
    if not mapping:
        raise HTTPException(status_code=404, detail="URL mapping not found.")
    db.delete(mapping)
    db.commit()
    return {"detail": "URL mapping deleted successfully."}

@app.get("/{short_code}")
def redirect_to_url(short_code: str, db: Session = Depends(get_db)):
    """
    Redirects short_code to original_url and increments the click analytics.
    """
    mapping = db.query(URLMapping).filter(URLMapping.short_code == short_code).first()
    if not mapping:
        raise HTTPException(status_code=404, detail="Short URL mapping not found.")
    
    # Increment analytics clicks
    mapping.clicks += 1
    db.commit()
    
    return RedirectResponse(url=mapping.original_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)

# Serve Frontend static directory
static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.get("/", response_class=HTMLResponse)
def get_index():
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        with open(index_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return "<h3>URL Shortener Frontend Directory is missing. Serve API endpoints only.</h3>"

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("app.main:app", host=host, port=port, reload=True)
