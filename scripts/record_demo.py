"""Record a synthetic five-role CampusOps walkthrough in a local browser."""
from datetime import datetime
from pathlib import Path
import shutil
import subprocess
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'deliverables' / 'demo'
OUT.mkdir(parents=True, exist_ok=True)
BASE = 'http://127.0.0.1:8001'
tag = datetime.now().strftime('%m%d-%H%M%S')
title = f'Demo: ED1 corridor light {tag}'
duplicate = f'Demo duplicate: ED1 light {tag}'
schedule = f'Demo ED1 light inspection {tag}'


def hold(page, seconds=2.3):
    page.wait_for_timeout(int(seconds * 1000))


def login(page, user):
    page.goto(BASE)
    expect(page.get_by_role('heading', name='A place for everyone.')).to_be_visible()
    hold(page, 1.6)
    page.get_by_label('Username', exact=True).fill(user)
    page.get_by_label('Password', exact=True).fill('CampusOps@123')
    page.get_by_role('button', name='Enter workspace').click()
    expect(page.locator('.stats-grid')).to_be_visible()
    hold(page, 2.3)
    print('login', user, flush=True)


def logout(page):
    page.get_by_role('button', name='Sign out').evaluate('(el) => el.click()')
    expect(page.get_by_role('heading', name='A place for everyone.')).to_be_visible()
    hold(page, 1.0)


def nav(page, name):
    page.get_by_role('button', name=name, exact=True).click()
    hold(page, 2.0)


def new_report(page, name, photo=False):
    page.get_by_role('button', name='New complaint', exact=True).click()
    dialog = page.get_by_role('dialog')
    expect(dialog).to_be_visible()
    hold(page)
    dialog.get_by_label('What needs attention?').fill(name)
    dialog.get_by_label('Building or area').select_option(label='Engineering Department 1 (ED1)')
    dialog.get_by_label('Room, department, road or nearby landmark').fill('CSE office corridor, second floor')
    dialog.get_by_label('Service category').select_option('lighting')
    dialog.get_by_label('A little more detail').fill('The demo corridor light is flickering and needs inspection.')
    if photo:
        dialog.locator('input[type=file]').set_input_files(str(OUT / 'demo-light.jpg'))
    hold(page, 2.0)
    dialog.get_by_role('button', name='Submit complaint').click()
    expect(page.get_by_role('dialog').get_by_role('heading', name=name)).to_be_visible()
    hold(page, 3.0)
    page.get_by_role('button', name='Close dialog').click()
    print('report', name, flush=True)


def open_report(page, name):
    page.get_by_label('Search complaints').fill(name)
    expect(page.get_by_role('button', name=name, exact=False)).to_be_visible()
    page.get_by_role('button', name=name, exact=False).first.click()
    expect(page.get_by_role('dialog').get_by_role('heading', name=name)).to_be_visible()
    hold(page, 2.5)


def action(page, name, note=None, label=None):
    dialog = page.get_by_role('dialog')
    dialog.get_by_role('button', name=name, exact=True).click()
    if note is not None:
        dialog.get_by_label(label or 'Notes', exact=True).fill(note)
    hold(page, 1.0)
    dialog.get_by_role('button', name='Save update').click()
    expect(dialog.get_by_role('button', name='Save update')).not_to_be_visible()
    hold(page, 2.0)


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
    context = browser.new_context(viewport={'width': 1280, 'height': 720}, device_scale_factor=1,
                                  locale='en-IN', record_video_dir=str(OUT), record_video_size={'width':1280,'height':720})
    page = context.new_page()
    page.set_default_timeout(12000)
    try:
        login(page, 'student')
        nav(page, 'Campus registry')
        hold(page, 2.0)
        nav(page, 'My complaints')
        new_report(page, title, photo=True)
        nav(page, 'My complaints')
        open_report(page, title)
        page.get_by_role('button', name='Close dialog').click()
        logout(page)

        login(page, 'resident')
        new_report(page, duplicate)
        logout(page)

        login(page, 'coordinator')
        nav(page, 'Complaints')
        page.get_by_role('button', name='Unassigned', exact=True).click()
        hold(page, 2.5)
        open_report(page, title)
        action_dialog = page.get_by_role('dialog')
        action_dialog.get_by_role('button', name='Link duplicate incident').click()
        action_dialog.get_by_label('Find related complaint').fill(duplicate)
        expect(action_dialog.get_by_label('Complaint to link').locator('option')).to_have_count(2)
        action_dialog.get_by_label('Complaint to link').select_option(index=1)
        action_dialog.get_by_label('Merge reason').fill('Same light and location reported by two campus users.')
        hold(page, 2.0)
        action_dialog.get_by_role('button', name='Save update').click()
        hold(page, 2.0)
        action_dialog.get_by_role('button', name='Assign / reassign').click()
        action_dialog.get_by_label('Team member').select_option(label='Priya Menon · Engineer')
        action_dialog.get_by_label('Notes', exact=True).fill('Inspect the light and record the repair.')
        action_dialog.get_by_role('button', name='Save update').click()
        hold(page, 3.0)
        action_dialog.get_by_role('button', name='Close dialog').click()
        logout(page)

        login(page, 'engineer')
        nav(page, 'My work')
        open_report(page, title)
        page.get_by_role('button', name='Show priority history', exact=False).click()
        hold(page, 2.0)
        action(page, 'Acknowledge task')
        action(page, 'Start work')
        action(page, 'Add a progress note', 'Inspection started; checking the fitting.')
        action(page, 'Waiting for parts', 'Replacement driver requested.')
        action(page, 'Start work')
        action(page, 'Mark resolved', 'Replaced the demo light driver and tested the fitting.', 'Repair summary')
        page.get_by_role('button', name='Close dialog').click()
        logout(page)

        login(page, 'student')
        page.get_by_role('button', name='Notifications').click()
        hold(page, 3.0)
        page.get_by_role('button', name='Notifications').click()
        nav(page, 'My complaints')
        open_report(page, title)
        action(page, 'Confirm resolution')
        action(page, 'Issue still exists', 'The demo light flickered again after the repair.', 'What still needs attention?')
        page.get_by_role('button', name='Close dialog').click()
        logout(page)

        login(page, 'coordinator')
        nav(page, 'Complaints')
        open_report(page, title)
        page.get_by_role('dialog').get_by_role('button', name='Assign / reassign').click()
        page.get_by_role('dialog').get_by_label('Team member').select_option(label='Ravi Kumar · Technician')
        page.get_by_role('dialog').get_by_label('Notes', exact=True).fill('Follow up on the reopened issue.')
        page.get_by_role('dialog').get_by_role('button', name='Save update').click()
        hold(page, 2.0)
        page.get_by_role('button', name='Close dialog').click()
        logout(page)

        login(page, 'technician')
        nav(page, 'My work')
        open_report(page, title)
        action(page, 'Acknowledge task')
        action(page, 'Start work')
        action(page, 'Mark resolved', 'Checked the replacement and secured the connection.', 'Repair summary')
        page.get_by_role('button', name='Close dialog').click()
        logout(page)

        login(page, 'coordinator')
        nav(page, 'Maintenance')
        page.get_by_role('button', name='New schedule').click()
        form = page.get_by_role('dialog')
        form.get_by_label('Title').fill(schedule)
        form.get_by_label('Category').select_option('lighting')
        form.get_by_label('Interval (days)').fill('30')
        form.locator('select[name=asset_id]').select_option(label='DEMO-ED1-LIGHT · Demo corridor light')
        form.get_by_label('Owner').select_option(label='Priya Menon · Engineer')
        form.get_by_label('Checklist items').fill('Inspect fitting\nTest light operation')
        hold(page, 2.0)
        form.get_by_role('button', name='Create schedule').click()
        expect(form).not_to_be_visible()
        hold(page, 2.0)
        subprocess.run([str(ROOT / '.venv/bin/python'), 'manage.py', 'generate_maintenance'], cwd=ROOT, check=True, capture_output=True)
        page.reload()
        expect(page.get_by_role('button', name='Maintenance', exact=True)).to_be_visible()
        nav(page, 'Maintenance')
        page.get_by_role('button', name='All Schedules', exact=False).click()
        hold(page, 2.5)
        page.get_by_role('button', name='Upcoming & Overdue', exact=False).click()
        hold(page, 2.5)
        page.get_by_text(schedule, exact=True).first.click()
        expect(page.get_by_role('dialog')).to_be_visible()
        hold(page, 2.0)
        for item in page.get_by_role('dialog').locator('input[type=checkbox]').all():
            item.check()
        page.get_by_role('dialog').get_by_label('Findings / notes').fill('No fault found during scheduled inspection.')
        page.get_by_role('dialog').get_by_role('button', name='Complete inspection').click()
        hold(page, 2.5)
        nav(page, 'Reports & Analytics')
        hold(page, 3.0)
        page.get_by_role('button', name='Export report').click()
        form = page.get_by_role('dialog')
        hold(page, 2.0)
        form.get_by_role('button', name='Generate export').click()
        hold(page, 3.0)
        nav(page, 'Campus registry')
        page.get_by_role('button', name='View history for Demo corridor light').click()
        hold(page, 3.0)
        page.get_by_role('button', name='Close dialog').click()
        logout(page)

        login(page, 'admin')
        nav(page, 'Campus registry')
        hold(page, 2.0)
        nav(page, 'Reports & Analytics')
        hold(page, 2.0)
        hold(page, 3.0)
        print('walkthrough complete', flush=True)
    finally:
        video = page.video
        context.close()
        if video:
            shutil.move(video.path(), OUT / 'campusops-browser-raw.webm')
        browser.close()
        print('raw video', OUT / 'campusops-browser-raw.webm', flush=True)
