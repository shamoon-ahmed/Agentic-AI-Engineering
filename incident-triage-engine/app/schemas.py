from pydantic import BaseModel, Field
from typing import Annotated, Literal

class TicketInput(BaseModel):
    ticket_id : Annotated[str, Field(min_length=3, examples=["TKT-1042"])]
    customer_id : Annotated[str, Field(min_length=3, examples=["USR-4821"])]
    title : Annotated[str, Field(min_length=5, description="Title of the ticket like a short summary of the issue")]
    description : Annotated[str, Field(min_length=10, description="Description of the issue raised on the ticket")]

class TriageReport(BaseModel):
    ticket_id : str
    customer_id : str
    title : str
    severity : Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    root_cause : Annotated[str, Field(description="Plain English explanation of why the issue raised and why it broke")]
    proposed_fix : Annotated[str, Field(description="the exact action the agent wants permission to run")]
    citations : Annotated[list[str], Field(default_factory=list, description="the filenames where the agent got the fix from")]
    status : Literal["AWAITING_APPROVAL", "APPROVED", "REJECTED"] = "AWAITING_APPROVAL"

class ApprovalDecision(BaseModel):
    """Payload sent by a human engineer to approve or reject a proposed fix."""
    approved: bool
    reviewer_note: str = Field(default="", examples=["Verified timeout in billing logs."])

class ChatRequest(BaseModel):
    question: Annotated[str, Field(min_length=2, examples=["How many actions were logged this week?"])]
    thread_id: str = Field(default="default-chat", description="Optional ID for keeping conversation context.")

class ChatResponse(BaseModel):
    answer: str
    thread_id: str