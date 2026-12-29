import time
import uuid

import pytest
from playwright.sync_api import Page, expect

BASE_EMPLOYEE = {
    "age": "30",
    "position": "QA Engineer",
    "department": "Quality",
    "email": "e2e.user@example.com",
    "salary": "50000",
    "experience": "5",
}


def unique_name(label: str) -> str:
    # The backend store is in-memory and shared, so every test uses a unique name.
    return f"{label} {int(time.time())}-{uuid.uuid4().hex[:6]}"


def add_employee(page: Page, name: str) -> None:
    for field, value in {"name": name, **BASE_EMPLOYEE}.items():
        page.locator(f"#{field}").fill(value)
    page.locator("#submit-btn").click()
    expect(page.locator("#feedback")).to_have_text("Employee added successfully.")


def row_for(page: Page, name: str):
    return page.locator("tbody tr", has_text=name)


@pytest.fixture(autouse=True)
def open_app(page: Page, base_url: str):
    page.goto(base_url)
    expect(page.locator("#form-title")).to_have_text("Add Employee")


def test_add_employee(page: Page):
    name = unique_name("E2E Add")
    add_employee(page, name)

    row = row_for(page, name)
    expect(row).to_have_count(1)
    expect(row).to_contain_text(BASE_EMPLOYEE["position"])
    expect(row).to_contain_text(BASE_EMPLOYEE["department"])
    expect(row).to_contain_text(BASE_EMPLOYEE["email"])
    expect(page.locator("#name")).to_have_value("")


def test_edit_employee(page: Page):
    name = unique_name("E2E Edit")
    edited_name = f"{name} Updated"
    add_employee(page, name)

    page.get_by_role("button", name=f"Edit {name}").click()
    expect(page.locator("#form-title")).to_have_text("Edit Employee")
    expect(page.locator("#name")).to_have_value(name)

    page.locator("#name").fill(edited_name)
    page.locator("#salary").fill("65000")
    page.locator("#submit-btn").click()

    expect(page.locator("#feedback")).to_have_text("Employee updated successfully.")
    expect(row_for(page, edited_name)).to_contain_text("65000")
    expect(page.locator("tbody tr td:nth-child(2)", has_text=name).filter(has_not_text="Updated")).to_have_count(0)
    expect(page.locator("#form-title")).to_have_text("Add Employee")


def test_delete_employee(page: Page):
    name = unique_name("E2E Delete")
    add_employee(page, name)
    expect(row_for(page, name)).to_have_count(1)

    messages = []

    def accept(dialog):
        messages.append(dialog.message)
        dialog.accept()

    page.once("dialog", accept)
    page.get_by_role("button", name=f"Delete {name}").click()

    expect(page.locator("#feedback")).to_have_text("Employee deleted successfully.")
    expect(row_for(page, name)).to_have_count(0)
    assert "Delete this employee?" in messages[0]
