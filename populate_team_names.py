import argparse
import csv
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen


ENDPOINT = "https://3dl2fnsh51.execute-api.us-east-1.amazonaws.com/prod/first-search"


def get_team_name(team):
    return (
        team.get("team_nickname", "").strip()
        or team.get("team_name", "").strip()
        or team.get("team_name_calc", "").strip()
    )


def contains_team_number(team_name, team_number):
    if not team_number:
        return False
    pattern = rf"(?<!\d){re.escape(team_number)}(?!\d)"
    return re.search(pattern, team_name) is not None


def remove_team_number(team_name, team_number):
    if not team_number:
        return team_name
    pattern = rf"(?<!\d){re.escape(team_number)}(?!\d)"
    cleaned_name = re.sub(pattern, "", team_name)
    return re.sub(r"\s+", " ", cleaned_name).strip()


def main():
    parser = argparse.ArgumentParser(
        description="Populate Team Name in an FLL team CSV folder."
    )
    parser.add_argument(
        "folder",
        nargs="?",
        default=".",
        help="Folder containing pre_import.csv; import.csv is written there",
    )
    parser.add_argument("--request", default="sample_request.json")
    args = parser.parse_args()

    folder = Path(args.folder)
    input_csv = folder / "pre_import.csv"
    output_csv = folder / "import.csv"

    with input_csv.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        fieldnames = reader.fieldnames
        rows = list(reader)

    if (
        not fieldnames
        or "Pit #" not in fieldnames
        or "Team Number" not in fieldnames
        or "Team Name" not in fieldnames
    ):
        raise ValueError("CSV must contain 'Pit #', 'Team Number', and 'Team Name' columns")

    team_numbers = sorted({
        row["Team Number"].strip()
        for row in rows
        if row["Team Number"].strip()
    })

    request_data = json.loads(Path(args.request).read_text(encoding="utf-8"))
    request_data["query"]["size"] = 2000
    request_data["query"]["query"] = {
        "terms": {"team_number_yearly": team_numbers}
    }
    request_body = json.dumps(request_data).encode("utf-8")
    request = Request(
        ENDPOINT,
        data=request_body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urlopen(request, timeout=60) as response:
        results = json.load(response).get("results", [])

    names_by_number = {}
    for team in results:
        team_number = str(team.get("team_number_yearly", "")).strip()
        if not team_number:
            continue
        if team.get("flag_current_season") == "1" or team_number not in names_by_number:
            names_by_number[team_number] = get_team_name(team)

    matched = 0
    for row in rows:
        team_name = names_by_number.get(row["Team Number"].strip(), "")
        if team_name:
            row["Team Name"] = team_name
            matched += 1

    for row in rows:
        team_number = row["Team Number"].strip()
        team_name = row["Team Name"].strip()
        if team_name and contains_team_number(team_name, team_number):
            remove_number = input(
                f"Remove team number {team_number} from '{team_name}'? [y/N] "
            ).strip().lower()
            if remove_number == "y":
                row["Team Name"] = remove_team_number(team_name, team_number)

    rows.sort(key=lambda row: int(row["Team Number"].strip()))
    for pit_number, row in enumerate(rows, start=1):
        row["Pit #"] = str(pit_number)
        row["Round 1 Score"] = "-1"
        row["Round 2 Score"] = "-1"
        row["Round 3 Score"] = "-1"

    with output_csv.open("w", newline="", encoding="utf-8") as destination:
        writer = csv.DictWriter(destination, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {output_csv}: {matched}/{len(rows)} team names matched")


if __name__ == "__main__":
    main()
