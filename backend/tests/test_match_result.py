from app.main import calculate_match_result


def test_chasing_team_wins_by_remaining_wickets():
    assert calculate_match_result("India", 180, "Australia", 181, 6) == "Australia won by 4 wickets"


def test_first_innings_team_wins_by_runs():
    assert calculate_match_result("India", 180, "Australia", 165, 10) == "India won by 15 runs"


def test_equal_scores_are_tied():
    assert calculate_match_result("India", 180, "Australia", 180, 8) == "Match tied"
