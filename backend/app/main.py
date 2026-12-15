from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.auth import router as auth
from app.products import router as products
from app.dashboard import router as dashboard
from app.inventory import router as inventory
from app.workflows.count_workspace import router as count_workspace_router
from app.workflows.router import router as workflows_router
from app.workflows.supplier_ledger import router as supplier_ledger_router
from app.workflows.return_plans import router as return_plans_router
from app.workflows.invoice_matching import router as invoice_matching_router
from app.workflows.media import router as document_media_router
from app.workflows.po_issue import router as po_issue_router
from app.workflows.outputs import router as document_outputs_router
from app.workflows.design_service import router as document_design_router
from app.workflows.presentation_service import router as presentation_router
from app.workflows.delivery import router as document_delivery_router
from app.communications.document_router import router as document_mail_router
from app.workflows.retention import router as document_retention_router
from app.reports.credit_reconciliation import router as credit_reconciliation_router
from app.sales.split import router as split_checkout_router
from app.sales.collection_refunds import router as collection_refunds_router
from app.sales import split_refunds  # Register refunds before router inclusion.
from app.sales import split_history  # Historical reads never enable split posting.
from app.accounting.tender_flows import router as tender_flow_router
from app.inventory import branch_router
from app.inventory import transfer_router
from app.devices import router as devices
from app.employees import router as employees
from app.reports import router as reports
from app.accounting.foundation import router as accounting_preparation_router
from app.accounting.xlsx_export import router as reconciliation_xlsx_router
from app.business_settings import router as business_settings
from app.business_settings.pos_preferences import router as pos_selling_preferences_router
from app.business_settings.preferences import router as presentation_preferences_router
from app.subscriptions.warnings import router as subscription_warnings_router
from app.subscriptions import router as subscriptions
from app.subscriptions.platform_router import platform, business as commercial_billing
from app.customers import router as customers
from app.credit import router as credit
from app.expenses import router as expenses
from app.currencies import router as currencies
from app.shifts import router as shifts
from app.printing.router import router as printing
from app.printing.desktop_authority import router as desktop_print_authority_router
from app.business_operations.router import router as operations
from app.fiscal.router import router as fiscal

app = FastAPI(title="ApexRetail POS API")


def serialize_validation_errors(errors: list[dict]) -> list[dict[str, str]]:
    serialized: list[dict[str, str]] = []

    for error in errors:
        location = [
            str(part)
            for part in error.get("loc", [])
            if part not in {"body", "query", "path"}
        ]
        field = ".".join(location)
        message = str(error.get("msg", "Invalid value"))

        serialized.append(
            {
                "field": field,
                "message": message,
            }
        )

    return serialized


def error_payload(
    detail: str,
    *,
    field_errors: list[dict[str, str]] | None = None,
    code: str | None = None,
):
    payload = {
        "detail": detail,
        "message": detail,
    }

    if field_errors:
        payload["field_errors"] = field_errors

    if code:
        payload["code"] = code

    return payload

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://pos.apexpos.cloud",
        "https://backoffice.apexpos.cloud",
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost",
        "https://localhost",
        "capacitor://localhost",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from app.dispatch.router import router as delivery_dispatch
app.include_router(delivery_dispatch, prefix="/api")
from app.sales.split_collection_refunds import router as split_collection_refunds
app.include_router(split_collection_refunds, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(products.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(inventory.router, prefix="/api")
app.include_router(invoice_matching_router, prefix="/api")
app.include_router(return_plans_router, prefix="/api")
app.include_router(supplier_ledger_router, prefix="/api")
app.include_router(count_workspace_router, prefix="/api")
app.include_router(document_mail_router, prefix="/api")
app.include_router(document_design_router, prefix="/api")
app.include_router(presentation_router, prefix="/api")
app.include_router(workflows_router, prefix="/api")
app.include_router(document_media_router, prefix="/api")
app.include_router(po_issue_router, prefix="/api")
app.include_router(document_outputs_router, prefix="/api")
app.include_router(document_delivery_router, prefix="/api")
app.include_router(document_retention_router, prefix="/api")
app.include_router(credit_reconciliation_router, prefix="/api")
app.include_router(collection_refunds_router, prefix="/api")
from app.sales.split_capture import router as split_capture_router
app.include_router(split_capture_router,prefix="/api")
from app.sales.split_capture_saved_read import router as capture_saved_read_router
app.include_router(capture_saved_read_router,prefix="/api")
app.include_router(split_checkout_router, prefix="/api")
app.include_router(tender_flow_router, prefix="/api")
app.include_router(branch_router.router, prefix="/api")
app.include_router(transfer_router.router, prefix="/api")
app.include_router(devices.router, prefix="/api")
app.include_router(employees.router, prefix="/api")
app.include_router(reports, prefix="/api")
app.include_router(accounting_preparation_router, prefix="/api")
app.include_router(reconciliation_xlsx_router, prefix="/api")
app.include_router(business_settings.router, prefix="/api")
app.include_router(presentation_preferences_router, prefix="/api")
app.include_router(pos_selling_preferences_router, prefix="/api")
app.include_router(subscriptions.router, prefix="/api")
app.include_router(subscription_warnings_router, prefix="/api")
app.include_router(platform, prefix="/api")
app.include_router(commercial_billing, prefix="/api")
app.include_router(customers, prefix="/api")
app.include_router(credit, prefix="/api")
app.include_router(expenses, prefix="/api")
app.include_router(currencies, prefix="/api")
app.include_router(shifts, prefix="/api")
app.include_router(printing, prefix="/api")
app.include_router(desktop_print_authority_router, prefix="/api")
app.include_router(operations, prefix="/api")
app.include_router(fiscal, prefix="/api")


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    _request: Request,
    exc: RequestValidationError,
):
    field_errors = serialize_validation_errors(exc.errors())
    primary_error = field_errors[0] if field_errors else None

    if primary_error and primary_error["field"]:
        detail = (
            f"{primary_error['field']}: "
            f"{primary_error['message']}"
        )
    elif primary_error:
        detail = primary_error["message"]
    else:
        detail = "Request validation failed"

    return JSONResponse(
        status_code=422,
        content=error_payload(
            detail,
            field_errors=field_errors,
        ),
    )


@app.exception_handler(HTTPException)
async def handle_http_exception(
    _request: Request,
    exc: HTTPException,
):
    if isinstance(exc.detail, dict):
        detail = str(exc.detail.get("message") or "Request failed")
        code = exc.detail.get("code")
        code = str(code) if code else None
    else:
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
        code = None

    return JSONResponse(
        status_code=exc.status_code,
        content=error_payload(detail, code=code),
        headers=exc.headers,
    )

@app.get("/api/health")
async def health():
    return {"ok": True, "app": "ApexRetail POS"}

# Register sales routes after the FastAPI application is fully created.
# This avoids partial-router registration caused by import ordering.
from app.sales.router import router as sales_router

app.include_router(
    sales_router,
    prefix="/api",
)

from app.workflows.media_monochrome import router as media_monochrome_router
app.include_router(media_monochrome_router,prefix="/api")
