from leads.profile import TUTOR, Plan, Testimonial, TutorProfile


def profile(**changes) -> TutorProfile:
    return TutorProfile(name="Kim", headline="Tutor", **changes)


def test_the_first_testimonial_is_featured_and_the_rest_follow():
    first, second = Testimonial("Great", "A.", "x"), Testimonial("Fun", "B.", "y")
    tutor = profile(testimonials=(first, second))
    assert tutor.featured_testimonial == first and tutor.other_testimonials == (second,)


def test_no_testimonials_means_nothing_featured():
    tutor = profile()
    assert tutor.featured_testimonial is None and tutor.other_testimonials == ()


def test_a_new_profile_is_not_sample_and_has_no_photo_or_video():
    tutor = profile()
    assert not tutor.is_sample and tutor.photo == "" and tutor.video_url == ""


def test_the_shipped_profile_shows_no_sample_notes_and_is_complete():
    assert not TUTOR.is_sample and TUTOR.testimonials and TUTOR.credentials
    assert sum(plan.featured for plan in TUTOR.plans) == 1


def test_plans_are_not_featured_unless_asked():
    assert not Plan("Single", "$30", "per lesson", ()).featured


def test_first_name_is_the_first_word_of_the_name():
    named = TutorProfile(name="Justin Smith", headline="Tutor")
    blank = TutorProfile(name=" ", headline="Tutor")
    assert named.first_name == "Justin" and blank.first_name == ""


def test_the_shipped_profile_has_a_hook_and_a_short_headline():
    assert TUTOR.hook and len(TUTOR.headline) <= 50


def test_a_highlight_splits_its_paragraph():
    item = Testimonial("Good start.\n\nNow I love it. Really.", "R", "x", highlight="I love it")
    assert item.paragraphs() == [("Good start.", "", ""), ("Now ", "I love it", ". Really.")]


def test_no_highlight_keeps_paragraphs_whole():
    assert Testimonial("One.\n\nTwo.", "R", "x").paragraphs() == [("One.", "", ""), ("Two.", "", "")]


def test_the_shipped_highlight_is_in_the_quote():
    for item in TUTOR.testimonials:
        assert not item.highlight or item.highlight in item.quote
