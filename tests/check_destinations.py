"""Optional browser gate. Run with Playwright and Chromium in a clean checkout."""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app

with sync_playwright() as pl:
    b = pl.chromium.launch(executable_path=os.getenv("CHROME"))
    cc = app.command_center_state()
    assert cc['skills'] and all(set(x)=={'name','version','description','triggers','permissions','enabled','source','signed'} for x in cc['skills'])
    fixture = {key:cc[key] for key in ('skills','projects','dev_label')}
    fixture.update(briefing=['Fixture · repository registry'], panels=[
        x for x in cc['panels'] if x['id'] in ('dev','skills')])
    for w,h in [(1366,768),(390,844)]:
        p = b.new_page(viewport=dict(width=w,height=h))
        p.set_content(app.html())
        p.evaluate('cc=>renderHome(cc)',fixture)
        p.wait_for_timeout(450)
        for item in ('dev','skills','dev'):
            p.evaluate('id=>cardFor(id).focus()',item)
            p.keyboard.press('Enter')
            box = p.locator('#destinationContext')
            assert p.evaluate('destinationTitle===document.activeElement')
            text = box.inner_text()
            if item == 'dev':
                assert box.locator('select').input_value()==cc['projects'][0]['id']
                assert cc['projects'][0]['workspace'] in text
            else:
                assert all(s['name'] in text for s in cc['skills'])
            if os.getenv('CAPTURE'):
                p.screenshot(path=f"{os.environ['CAPTURE']}-{item}-{w}.png")
            p.keyboard.press('Tab')
            p.keyboard.press('Enter')
            p.evaluate('cc=>renderHome(cc)',fixture)
            assert p.evaluate('id=>cardFor(id)===document.activeElement',item)
            assert not box.count()
        p.close()
    b.close()
    print('PASS keyboard card round trips, refresh, summary and return at two widths')
