# Campus Events

University event registration system built with Django.

## Continuous integration (GitHub Actions)

The workflow in `.github/workflows/tests.yml` runs on every push to any branch and on every pull request that targets `main`. It uses Python 3.12, installs `requirements.txt`, and runs these commands with SQLite and no real secrets:

- `python manage.py check`
- `python manage.py makemigrations --check --dry-run`
- `python manage.py test`

### View results

1. Open the repository on GitHub.
2. Go to the **Actions** tab.
3. Select a workflow run to see each step and its log.

The run is marked with a red cross when any check or test fails. GitHub also shows the result on the pull request page when the workflow runs for a pull request.
