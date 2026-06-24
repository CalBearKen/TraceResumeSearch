import asyncio
from fastapi import FastAPI, Request
import uvicorn

app = FastAPI()

@app.post("/test")
async def test_upload(request: Request):
    form = await request.form(max_files=10005, max_fields=10005)
    files = form.getlist("files")
    
    def process_all():
        sizes = [len(f.file.read()) for f in files]
        return sizes

    sizes = await asyncio.to_thread(process_all)
    return {"count": len(files), "sizes": sizes[:2]}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)
