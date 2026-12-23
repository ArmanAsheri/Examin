# Examin — Quiz • Learn • Grow

A desktop application for managing classes and running multiple-choice exams.
Built with **Python**, **SQLite** and **CustomTkinter**.

## Features

- **Two roles:** admin/teacher and student. There is no open sign-up: the admin registers a student, then the student activates the account by choosing a password.
- **Classes** with join codes, **question banks** per class, and **exams** built from those questions.
- **Three independent time controls:** access window (start/end), total exam time, and an optional per-question timer.
- **Scoring:** every exam is shown out of 20 together with "correct out of total" (for example 50 of 100 = 10 of 20). A student's average is calculated from these scores out of 20. Unanswered questions are not counted as wrong, and there is no negative marking.
- **Rankings** per class (colors: green above 14, yellow above 8 up to 14, red 8 or less; students with no exam have no rank).
- **Exam Points:** 10 points per correct answer, doubled when every answer is correct; configurable rewards (extra score at point thresholds) and a bonus for the first perfect finisher.
- **Objections:** a student can object to an exam with one click; the admin is warned when more than 50% of participants object.
- Light and dark themes, database backup, and an About page.

## Screenshots

### Login
![Examin login screen](assets/screenshots/login.png)

### Teacher Panel
![Examin teacher panel](assets/screenshots/teacher-panel.png)

### Student Panel
![Examin student panel](assets/screenshots/student-panel.png)

## Run it

1. Install Python 3.9 or newer (on Windows tick **Add Python to PATH**).
2. Open a terminal in the `Examin` folder and install the libraries (first time only):

   ```
   pip install -r requirements.txt
   ```
3. Start the app:

   ```
   python main.py
   ```

> On Windows use `py main.py` if `python` is not found; on macOS/Linux use `python3 main.py`.
> On Linux you may also need `sudo apt install python3-tk`.

## First login

- **Admin:** username `admin`, password `admin1234` (change it in **Settings** after the first login).
> **Demo only:** This default credential is intended for local testing with fictional data. Do not use it in a real deployment.
- **Student:** the admin registers the student under **Students**; the student then opens the login page, chooses **Activate student account** and sets a password.

## Suggested workflow for the admin

1) Create a class → 2) register students → 3) give the class code to the students → 4) write questions in the **Question bank** → 5) create an exam.

## Project structure

| Path | Purpose |
|---|---|
| `main.py` | Entry point |
| `examin/app.py` | Main window, header, navigation |
| `examin/db.py` | SQLite database and all application logic (no GUI code) |
| `examin/views_*.py` | Pages (login, admin, student, exam) |
| `examin/widgets.py` | Shared UI components (labels, inputs, tables, dialogs, date picker) |
| `examin/theme.py` | Colors and fonts (light/dark) |
| `examin/dates.py` | Date parsing and formatting |
| `examin/layout.py` | Layout direction helpers |
| `assets/` | Logo and icons |
| `tests/test_logic.py` | Automated tests of the application logic |

Run the tests with `python tests/test_logic.py`.

## Credits

Created by Arman Asheri and Amireza Teymouri.
Contact: armanasheri@gmail.com, amirreza.viii@gmail.com


## Copyright

© 2026 Arman Asheri and Amirreza Teymouri. All rights reserved.
This project is publicly available for viewing and downloading for educational and portfolio purposes only.
Copying, modifying, redistributing, or using this project's source code without prior written permission from the authors is not permitted.
