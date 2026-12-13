"""随课程发行的只读题图。"""

from fastapi import APIRouter, HTTPException, Response

from app.services.diagrams import diagram_svg

router = APIRouter()


@router.get("/diagrams/{code}.svg")
def public_diagram(code: str) -> Response:
    image = diagram_svg(code)
    if image is None:
        raise HTTPException(status_code=404, detail="未找到该题图")
    return Response(image, media_type="image/svg+xml", headers={
        "Cache-Control": "public, max-age=3600",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "X-Content-Type-Options": "nosniff",
    })
