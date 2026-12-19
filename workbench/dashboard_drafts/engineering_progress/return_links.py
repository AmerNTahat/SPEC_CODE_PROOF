"""Return from a study's full history to the selected date and comparison."""
import json


def connect(folder, history, details):
    for study, dates in history.items():
        names=[key+'.html' for _,a,b,_ in dates for key in (a,b) if key]
        target='continuation/'+details[study]+'.html'
        for name in names:
            page=folder/name
            page.write_text(page.read_text().replace(f'href="{target}"',f'href="{target}?from={name}"'))
        page=folder/target
        script=f"""<script>
        const previousView=new URLSearchParams(location.search).get('from');
        if ({json.dumps(names)}.includes(previousView))
            document.querySelector('a.study').href='../'+previousView;
        </script>"""
        page.write_text(page.read_text().replace('</body>',script+'</body>'))

