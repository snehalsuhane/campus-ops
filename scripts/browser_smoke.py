"""Verify the complete service journey in Chromium and capture desktop/mobile views.

Uses clearly named test reports in the live demonstration database.
Run after building the frontend and starting Django on localhost:8001.
"""
import os
import sys
from pathlib import Path
from datetime import datetime
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / 'test-results'
OUTPUT.mkdir(exist_ok=True)
BASE = os.environ.get('CAMPUSOPS_URL', 'http://127.0.0.1:8001')


def login(page, username):
    page.goto(BASE)
    page.get_by_label('Username', exact=True).fill(username)
    page.get_by_label('Password', exact=True).fill('CampusOps@123')
    page.get_by_role('button', name='Enter workspace').click()
    expect(page.locator('.stats-grid')).to_be_visible()


if '--inspect-mobile' in sys.argv:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        context = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
        phone = context.new_page()
        login(phone, 'student')
        dimensions = phone.evaluate("() => ({inner: innerWidth, root: document.documentElement.scrollWidth, body: document.body.scrollWidth})")
        assert dimensions['inner'] == 390 and dimensions['root'] <= 390, dimensions
        phone.screenshot(path=str(OUTPUT / 'overview-mobile.png'), full_page=True)
        phone.get_by_role('button', name='New complaint', exact=True).click()
        expect(phone.get_by_role('dialog')).to_be_visible()
        phone.screenshot(path=str(OUTPUT / 'new-complaint-mobile.png'), full_page=True)
        assert phone.evaluate('document.documentElement.scrollWidth <= 390')
        print('Mobile layout verified at 390px:', dimensions)
        browser.close()
    sys.exit(0)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
    context = browser.new_context(viewport={'width': 1440, 'height': 1050}, locale='en-IN')
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(BASE)
    expect(page.get_by_role('heading', name='A place for everyone.')).to_be_visible()
    page.screenshot(path=str(OUTPUT / 'login-desktop.png'), full_page=True)
    login(page, 'student')
    title = 'Browser check: corridor light ' + datetime.now().strftime('%H%M%S')
    page.get_by_role('button', name='New complaint', exact=True).click()
    dialog = page.get_by_role('dialog')
    dialog.get_by_label('What needs attention?').fill(title)
    dialog.get_by_label('Building or area').select_option(label='Engineering Department 1 (ED1)')
    dialog.get_by_label('Room, department, road or nearby landmark').fill('CSE office, second floor')
    dialog.get_by_label('Service category').select_option('lighting')
    dialog.get_by_label('A little more detail').fill('The ceiling light is not turning on. Please inspect the fitting.')
    dialog.get_by_role('button', name='Submit complaint').click()
    expect(page.get_by_role('dialog').get_by_role('heading', name=title)).to_be_visible()
    expect(page.get_by_role('dialog').get_by_text('Routine service request', exact=False)).to_be_visible()
    page.get_by_role('button', name='Close dialog').click()
    page.get_by_role('button', name='Sign out').click()
    login(page, 'coordinator')
    page.get_by_role('button', name='Complaints', exact=True).click()
    page.get_by_label('Search complaints').fill(title)
    page.get_by_role('button', name=title, exact=False).click()
    page.get_by_role('button', name='Assign / reassign', exact=True).click()
    page.get_by_label('Team member').select_option(label='Priya Menon · Engineer')
    page.get_by_label('Notes', exact=True).fill('Please inspect this light.')
    page.get_by_role('button', name='Save update').click()
    page.get_by_role('button', name='Close dialog').click()
    page.get_by_role('button', name='Sign out').click()
    login(page, 'engineer')
    page.screenshot(path=str(OUTPUT / 'overview-desktop.png'), full_page=True)
    page.get_by_role('button', name='Complaints', exact=True).click()
    page.get_by_label('Search complaints').fill(title)
    page.get_by_role('button', name=title, exact=False).click()
    for action, note in [('Acknowledge task', ''), ('Start work', ''), ('Add a progress note', 'Staff-only browser check note'), ('Mark resolved', 'Replaced the lamp, checked the fitting, and confirmed operation.')]:
        dialog = page.get_by_role('dialog')
        dialog.get_by_role('button', name=action, exact=True).click()
        if note:
            dialog.get_by_label('Repair summary' if action == 'Mark resolved' else 'Notes', exact=True).fill(note)
        if action == 'Add a progress note':
            dialog.get_by_label('Visible to staff only').check()
        dialog.get_by_role('button', name='Save update').click()
        expect(dialog.get_by_role('button', name='Save update')).not_to_be_visible()
    expect(page.get_by_role('dialog').get_by_text('Awaiting verification', exact=True)).to_be_visible()
    page.screenshot(path=str(OUTPUT / 'complaint-detail-desktop.png'), full_page=True)
    page.get_by_role('button', name='Close dialog').click()
    page.get_by_role('button', name='Sign out').click()
    login(page, 'student')
    page.get_by_role('button', name='My complaints', exact=True).click()
    page.get_by_label('Search complaints').fill(title)
    page.get_by_role('button', name=title, exact=False).click()
    expect(page.get_by_role('dialog').get_by_text('Staff-only browser check note', exact=False)).not_to_be_visible()
    page.get_by_role('button', name='Confirm resolution', exact=True).click()
    page.get_by_role('button', name='Save update').click()
    expect(page.get_by_role('dialog').get_by_text('Closed', exact=True)).to_be_visible()
    page.get_by_role('button', name='Issue still exists', exact=True).click()
    page.get_by_label('What still needs attention?').fill('The issue has returned and needs another inspection.')
    page.get_by_role('button', name='Save update').click()
    expect(page.get_by_role('dialog').get_by_text('Issue reopened', exact=True)).to_be_visible()
    page.get_by_role('button', name='Close dialog').click()
    page.get_by_role('button', name='Sign out').click()
    login(page, 'coordinator')
    page.get_by_role('button', name='Complaints', exact=True).click()
    page.get_by_label('Search complaints').fill(title)
    page.get_by_role('button', name=title, exact=False).click()
    page.get_by_role('button', name='Assign / reassign', exact=True).click()
    page.get_by_label('Team member').select_option(label='Ravi Kumar · Technician')
    page.get_by_label('Notes', exact=True).fill('Inspect the reopened lighting issue and report findings.')
    page.get_by_role('button', name='Save update').click()
    expect(page.get_by_role('dialog').locator('.detail-side .person')).to_contain_text('Ravi Kumar')
    page.get_by_role('button', name='Close dialog').click()
    page.get_by_role('button', name='Sign out').click()
    login(page, 'technician')
    page.get_by_role('button', name='My work', exact=True).click()
    expect(page.get_by_role('button', name=title, exact=False)).to_be_visible()
    page.get_by_role('button', name=title, exact=False).click()
    page.get_by_role('button', name='Acknowledge task', exact=True).click()
    page.get_by_role('button', name='Save update').click()
    expect(page.get_by_role('dialog').get_by_text('Acknowledged', exact=True)).to_be_visible()
    page.get_by_role('button', name='Close dialog').click()
    page.get_by_role('button', name='Sign out').click()
    login(page, 'admin')
    page.get_by_role('button', name='Campus registry', exact=True).click()
    expect(page.get_by_role('link', name='Configure registry')).to_be_visible()
    mobile = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    phone = mobile.new_page()
    login(phone, 'student')
    phone.screenshot(path=str(OUTPUT / 'overview-mobile.png'), full_page=True)
    assert phone.evaluate('innerWidth === 390 && document.documentElement.scrollWidth <= 390'), 'Mobile page overflows its configured viewport'
    phone.get_by_role('button', name='New complaint', exact=True).click()
    expect(phone.get_by_role('dialog')).to_be_visible()
    phone.screenshot(path=str(OUTPUT / 'new-complaint-mobile.png'), full_page=True)
    mobile.close()
    assert not errors, f'Browser errors: {errors}'
    context.close()
    browser.close()
    print('Browser checks passed: login, submission, staff progress/private notes, resolution, verification, reopening, assignment, technician work, admin registry, and mobile layout.')
    print(f'Screenshots: {OUTPUT}')
