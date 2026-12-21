from leads.profile import TUTOR, Plan, Testimonial, TutorProfile


def profile(**changes) -> TutorProfile:
    return TutorProfile(name="Kim", headline="Tutor", bio="Hello", **changes)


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


def test_the_shipped_profile_is_marked_as_sample_and_complete():
    assert TUTOR.is_sample and TUTOR.testimonials and TUTOR.credentials
    assert sum(plan.featured for plan in TUTOR.plans) == 1


def test_plans_are_not_featured_unless_asked():
    assert not Plan("Single", "$30", "per lesson", ()).featured


def test_first_name_is_the_first_word_of_the_name():
    named = TutorProfile(name="Justin Smith", headline="Tutor", bio="Hello")
    blank = TutorProfile(name=" ", headline="Tutor", bio="Hello")
    assert named.first_name == "Justin" and blank.first_name == ""


def test_the_shipped_profile_has_a_hook_and_short_points():
    assert TUTOR.hook and 2 <= len(TUTOR.points) <= 3
