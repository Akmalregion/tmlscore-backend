from fastapi import FastAPI

app = FastAPI(
    title="TMLScore API",
    description="AI-powered Credit Scoring Platform",
    version="1.0.0"
)

@app.get("/")
def root():
    return {
        "status": "success",
        "message": "Welcome to TMLScore API"
    }