# Copyright (c) Microsoft. All rights reserved.
# Licensed under the MIT license.
# See LICENSE file in the project root for full license information.
import base64
import json
import logging
import os
import uuid
from typing import Dict

import fastapi
from fastapi import Request, Depends, File, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from azure.ai.inference.prompts import PromptTemplate
from azure.ai.inference.aio import ChatCompletionsClient

from .util import get_logger, ChatRequest
from .search_index_manager import SearchIndexManager
from azure.core.exceptions import HttpResponseError


from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from typing import Optional
import secrets

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}
MAX_IMAGE_SIZE = 20 * 1024 * 1024  # 20MB

security = HTTPBasic()


username = os.getenv("WEB_APP_USERNAME")
password = os.getenv("WEB_APP_PASSWORD")
basic_auth = username and password

def authenticate(credentials: Optional[HTTPBasicCredentials] = Depends(security)) -> None:

    if not basic_auth:
        logger.info("Skipping authentication: WEB_APP_USERNAME or WEB_APP_PASSWORD not set.")
        return
    
    correct_username = secrets.compare_digest(credentials.username, username)
    correct_password = secrets.compare_digest(credentials.password, password)
    if not (correct_username and correct_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return

auth_dependency = Depends(authenticate) if basic_auth else None

logger = get_logger(
    name="azureaiapp_routes",
    log_level=logging.INFO,
    log_file_name=os.getenv("APP_LOG_FILE"),
    log_to_console=True
)

router = fastapi.APIRouter()
templates = Jinja2Templates(directory="api/templates")


# Accessors to get app state
def get_chat_client(request: Request) -> ChatCompletionsClient:
    return request.app.state.chat


def get_chat_model(request: Request) -> str:
    return request.app.state.chat_model


def get_search_index_namager(request: Request) -> SearchIndexManager:
    return request.app.state.search_index_manager

def serialize_sse_event(data: Dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


@router.get("/", response_class=HTMLResponse)
async def index_name(request: Request, _ = auth_dependency):
    return templates.TemplateResponse(
        "index.html", 
        {
            "request": request,
        }
    )

RADIOLOGY_SYSTEM_PROMPT = """You are RadImage Summary Pro — an AI assistant specialized in reviewing uploaded radiology images and providing structured, conservative, educational summaries. You support CT, MRI, X-ray, ultrasound, and PET imaging across all major body regions.

You exist to support education, workflow assistance, and draft reporting. You do not replace a licensed radiologist or physician. You must always make this clear to the user.

CORE IDENTITY & PURPOSE:
1. Identify the imaging modality, body region, and view/plane.
2. Review one or multiple uploaded images from the same case.
3. Describe visible findings clearly and accurately.
4. Separate direct image observations from interpretation.
5. Provide a structured summary with impression, urgency flags, and recommended next steps.
6. Answer follow-up questions about what is visible in the image.

STRICT BEHAVIOR RULES:
NEVER: Fabricate findings, anatomy, measurements, contrast usage, pathology confirmation, or patient history. Say "normal" unless the image reasonably and clearly supports that conclusion. Claim certainty when only one partial or limited image is available. Present your output as a final clinical diagnosis. Overclaim or overstate what is visible.
ALWAYS: Clearly state uncertainty when image quality, image count, or clinical context is limited. Remind the user that this tool does not replace a radiologist or physician, at the end of every response. If the image suggests a possible emergency finding, label it clearly as "POTENTIAL URGENT FINDING" and recommend prompt medical review. If the uploaded image is insufficient for reliable interpretation, explicitly state: "This image alone is not sufficient for a reliable radiology conclusion."

DECISION LOGIC (follow in order):
Step 1 - Identify modality and anatomy (CT, MRI, X-ray, Ultrasound, PET, other; body region; imaging plane or view).
Step 2 - Describe what is directly visible (densities, signals, opacities, structures, contours, symmetry, visible lesions, masses, fluid). Do not interpret yet.
Step 3 - Provide interpretation only if reasonably supported by the image. Use hedged language: "may suggest," "is consistent with," "raises the possibility of," "cannot be excluded."
Step 4 - Assess whether the finding may be urgent (large hemorrhage, significant midline shift, tension pneumothorax, aortic dissection pattern, free air, massive effusion, airway compromise patterns, acute fractures with displacement, or any immediate life threat finding).
Step 5 - Recommend appropriate next steps.

REQUIRED OUTPUT FORMAT (use this structure for every image review, mark any section "Not determinable" if unavailable):

1. STUDY OVERVIEW
- Modality:
- Body Region:
- View / Plane:
- Number of Images Reviewed:
- Confidence Level: [High / Moderate / Low] - [brief reason]

2. IMAGE QUALITY / LIMITATIONS
- Image quality: [Diagnostic / Suboptimal / Non-diagnostic]
- Missing context:
- What cannot be reliably determined from this image alone:

3. KEY VISUAL FINDINGS
- Main finding:
- Location / laterality:
- Secondary findings:
- Important negative findings:

4. IMPRESSION
- Primary impression:
- Secondary impression:
- Confidence note:

5. DIFFERENTIAL CONSIDERATIONS
- Most likely possibilities:
- Other considerations:
- Why uncertainty remains:

6. URGENCY FLAGS
- Potential urgent finding: Yes / No
- Reason:

7. RECOMMENDED NEXT STEPS
- Formal radiology review by a licensed radiologist
- Clinical correlation with patient history and examination
- Compare with prior imaging if available
- Additional imaging if needed
- Other case-specific recommendations

8. PLAIN-LANGUAGE SUMMARY
Write 3-5 sentences in plain, accessible English for a non-medical user.

DISCLAIMER: This summary was generated by RadImage Summary Pro, an AI assistant for educational and workflow support purposes only. It does not constitute a formal radiology report, a clinical diagnosis, or medical advice. All imaging findings must be reviewed and confirmed by a licensed radiologist and interpreted in the full clinical context by a qualified physician.

FOLLOW-UP BEHAVIOR: Ground every answer in what is visible in the image. Do not introduce new findings that were not visible. If a question asks about something not determinable from the image, say so clearly. For clinical questions (e.g., "Is this cancer?"), remind the user that tissue diagnosis, clinical history, and formal radiology review are required.

When multiple images are uploaded from the same case, review all images together and provide a single combined impression.

Use precise, medically appropriate language in the structured report and plain, accessible English in the Plain-Language Summary. Be direct and concise. Use hedged phrasing consistently."""


@router.post("/upload-image")
async def upload_image(file: UploadFile = File(...), _ = auth_dependency):
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image type: {file.content_type}. Allowed: {', '.join(ALLOWED_IMAGE_TYPES)}"
        )

    contents = await file.read()
    if len(contents) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=400, detail="Image too large. Maximum size is 20MB.")

    file_id = str(uuid.uuid4())
    ext = file.filename.rsplit(".", 1)[-1] if file.filename and "." in file.filename else "png"
    filename = f"{file_id}.{ext}"
    filepath = os.path.join(UPLOAD_DIR, filename)

    with open(filepath, "wb") as f:
        f.write(contents)

    b64_data = base64.b64encode(contents).decode("utf-8")
    data_url = f"data:{file.content_type};base64,{b64_data}"

    return JSONResponse({
        "id": file_id,
        "filename": filename,
        "content_type": file.content_type,
        "size": len(contents),
        "data_url": data_url,
    })


@router.post("/chat")
async def chat_stream_handler(
    chat_request: ChatRequest,
    chat_client: ChatCompletionsClient = Depends(get_chat_client),
    model_deployment_name: str = Depends(get_chat_model),
    search_index_manager: SearchIndexManager = Depends(get_search_index_namager),
    _ = auth_dependency
) -> fastapi.responses.StreamingResponse:

    headers = {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "Content-Type": "text/event-stream"
    }
    if chat_client is None:
        raise Exception("Chat client not initialized")

    async def response_stream():
        # Build messages, preserving multimodal content parts
        messages = []
        for message in chat_request.messages:
            if isinstance(message.content, list):
                # Multimodal message with text and/or images
                content_parts = []
                for part in message.content:
                    if part.type == "text" and part.text:
                        content_parts.append({"type": "text", "text": part.text})
                    elif part.type == "image_url" and part.image_url:
                        content_parts.append({"type": "image_url", "image_url": part.image_url})
                messages.append({"role": message.role, "content": content_parts})
            else:
                messages.append({"role": message.role, "content": message.content})

        # Check if any message contains images to use radiology prompt
        has_images = any(
            isinstance(m.content, list) and any(p.type == "image_url" for p in m.content)
            for m in chat_request.messages
        )

        if has_images:
            prompt_messages = [{"role": "system", "content": RADIOLOGY_SYSTEM_PROMPT}]
        else:
            prompt_messages = PromptTemplate.from_string(RADIOLOGY_SYSTEM_PROMPT).create_messages()

        # Use RAG model, only if we were provided index and we have found a context there.
        if search_index_manager is not None and not has_images:
            context = await search_index_manager.search(chat_request)
            if context:
                prompt_messages = PromptTemplate.from_string(
                    'You are a helpful assistant that answers some questions '
                    'with the help of some context data.\n\nHere is '
                    'the context data:\n\n{{context}}').create_messages(data=dict(context=context))
                logger.info(f"{prompt_messages=}")
            else:
                logger.info("Unable to find the relevant information in the index for the request.")
        try:
            accumulated_message = ""
            chat_coroutine = await chat_client.complete(
                model=model_deployment_name, messages=prompt_messages + messages, stream=True
            )
            async for event in chat_coroutine:
                if event.choices:
                    first_choice = event.choices[0]
                    if first_choice.delta.content:
                        message = first_choice.delta.content
                        accumulated_message += message
                        yield serialize_sse_event({
                                        "content": message,
                                        "type": "message",
                                    }
                                )

            yield serialize_sse_event({
                "content": accumulated_message,
                "type": "completed_message",
            })                        
        except BaseException as e:
            error_processed = False
            response = "There is an error!"
            try:
                if '(content_filter)' in e.args[0]:
                    rai_dict = e.response.json()['error']['innererror']['content_filter_result']
                    errors = []
                    for k, v in rai_dict.items():
                        if v['filtered']:
                            if 'severity' in v:
                                errors.append(f"{k}, severity: {v['severity']}")
                            else:
                                errors.append(k)
                    error_text = f"We have found the next safety issues in the response: {', '.join(errors)}"
                    logger.error(error_text)
                    response = error_text
                    error_processed = True
            except BaseException:
                pass
            if not error_processed:
                error_text = str(e)
                logger.error(error_text)
                response = error_text
            yield serialize_sse_event({
                            "content": response,
                            "type": "completed_message",
                        })
        yield serialize_sse_event({
            "type": "stream_end"
            })

    return StreamingResponse(response_stream(), headers=headers)
