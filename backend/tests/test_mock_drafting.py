from app.services.drafting import mock


def test_a_stated_period_is_resolved_and_not_asked_again():
    result = mock.generate_clarify_result("The streetlight has been out since 3 months")

    assert result.answers["period"] == "Last 6 months"
    assert "period" not in [q.key for q in result.questions]


def test_a_long_stated_period_buckets_to_more_than_two_years():
    result = mock.generate_clarify_result("This pothole has been there for 5 years")

    assert result.answers["period"] == "More than 2 years"


def test_no_stated_period_still_asks_the_question():
    result = mock.generate_clarify_result("There is a pothole outside my house")

    assert "period" not in result.answers
    assert "period" in [q.key for q in result.questions]


def test_a_named_authority_is_resolved_and_not_asked_again():
    result = mock.generate_clarify_result("PWD has not repaired the road outside my house")

    assert result.answers["knowsAuthority"] == "Yes, I know the department"
    assert "knowsAuthority" not in [q.key for q in result.questions]


def test_no_named_authority_still_asks_the_question():
    result = mock.generate_clarify_result("The road outside my house is broken")

    assert "knowsAuthority" not in result.answers
    assert "knowsAuthority" in [q.key for q in result.questions]


def test_record_type_options_narrow_to_what_the_wording_points_to():
    result = mock.generate_clarify_result("I want to know how much was spent on this repair")

    record_question = next(q for q in result.questions if q.key == mock.RECORD_TYPES_KEY)
    assert record_question.options == ["Budget/expenditure details"]
    assert record_question.multi is True


def test_record_type_options_combine_every_type_the_wording_points_to():
    result = mock.generate_clarify_result("I complained about the cost of the contractor's work order")

    record_question = next(q for q in result.questions if q.key == mock.RECORD_TYPES_KEY)
    assert set(record_question.options) == {
        "Work order for repair",
        "Budget/expenditure details",
        "Correspondence regarding the issue",
    }


def test_record_type_options_fall_back_to_the_full_menu_when_nothing_matches():
    result = mock.generate_clarify_result("The road near my house has a problem")

    record_question = next(q for q in result.questions if q.key == mock.RECORD_TYPES_KEY)
    assert set(record_question.options) == set(mock.RECORD_TYPE_REQUESTS)


def test_everything_resolved_leaves_only_the_record_type_question():
    result = mock.generate_clarify_result("PWD has ignored this pothole on Vikas Marg since 8 months")

    assert result.answers == {"period": "Last 1 year", "knowsAuthority": "Yes, I know the department"}
    assert [q.key for q in result.questions] == [mock.RECORD_TYPES_KEY]


def test_a_grievance_naming_no_place_asks_where_first_with_a_typed_answer():
    result = mock.generate_clarify_result("The road outside my house has been broken for two years.")

    assert result.questions[0].key == mock.LOCATION_KEY
    assert result.questions[0].options == []


def test_a_named_road_or_a_location_line_is_not_asked_again():
    for grievance in (
        "Potholes on Vikas Marg for two years",
        "Broken road for two years\nLocation: Ring Road, near AIIMS",
    ):
        keys = [question.key for question in mock.generate_clarify_result(grievance).questions]
        assert mock.LOCATION_KEY not in keys


def test_the_typed_location_goes_into_every_request_title():
    requests = mock.decompose_grievance("", {"location": "Ring Road near AIIMS flyover"})

    assert len(requests) == 3
    assert all(request.title.endswith("(location: Ring Road near AIIMS flyover)") for request in requests)


def test_a_typed_record_type_becomes_its_own_request_next_to_the_chosen_ones():
    requests = mock.decompose_grievance("", {mock.RECORD_TYPES_KEY: "Inspection report; muster roll of the labourers"})

    assert [request.title for request in requests] == [
        "Copy of the most recent inspection/quality-check report for the road",
        "Copy of the muster roll of the labourers",
    ]
    assert [request.id for request in requests] == ["RQ-001", "RQ-002"]


def test_only_typed_record_types_do_not_add_the_default_three():
    requests = mock.decompose_grievance("", {mock.RECORD_TYPES_KEY: "Details of the contractor's bills"})

    assert [request.title for request in requests] == ["Details of the contractor's bills"]


def test_typed_record_titles_read_as_requests_for_a_record():
    assert mock.typed_record_title("Measurement book entries.") == "Copy of the measurement book entries"
    assert mock.typed_record_title("MB entries") == "Copy of the MB entries"
    assert mock.typed_record_title("copies of the site photos") == "Copies of the site photos"
