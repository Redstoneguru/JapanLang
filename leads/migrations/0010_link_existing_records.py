"""Links the trial bookings and guide requests already saved to the accounts they belong to
(accounts/identity.py does it for new ones):

- a prospect who became a student, to that student account;
- a sign-up's own lead ("app"), to the account with that email;
- everything else under an address a confirmed account owns (any spelling that reaches the
  same inbox), to that account.
"""

from django.db import migrations

GMAIL = {"gmail.com", "googlemail.com"}
ACCOUNT_ROLES = ("learner", "student")


def email_key(email):
    """A frozen copy of scheduling/email_keys.py's email_key, so later changes can't alter this migration."""
    local, _, domain = (email or "").strip().lower().partition("@")
    local = local.split("+", 1)[0]
    if domain in GMAIL:
        local, domain = local.replace(".", ""), "gmail.com"
    return f"{local}@{domain}"


def confirmed_accounts(User):
    accounts = User.objects.filter(role__in=ACCOUNT_ROLES, email_confirmed_at__isnull=False).exclude(email="")
    return {email_key(user.email): user.pk for user in accounts}


def link_by_inbox(model, owners):
    for row in model.objects.filter(account__isnull=True).exclude(email=""):
        owner = owners.get(email_key(row.email))
        if owner:
            model.objects.filter(pk=row.pk).update(account_id=owner)


def link_signup_leads(Lead, User):
    for user in User.objects.filter(role__in=ACCOUNT_ROLES).exclude(email=""):
        Lead.objects.filter(guide="app", email__iexact=user.email, account__isnull=True).update(account_id=user.pk)


def forwards(apps, schema_editor):
    User, Lead = apps.get_model("accounts", "User"), apps.get_model("leads", "Lead")
    Prospect = apps.get_model("scheduling", "Prospect")
    for prospect in Prospect.objects.filter(student__isnull=False, account__isnull=True):
        Prospect.objects.filter(pk=prospect.pk).update(account_id=prospect.student_id)
    link_signup_leads(Lead, User)
    owners = confirmed_accounts(User)
    link_by_inbox(Prospect, owners)
    link_by_inbox(Lead, owners)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0005_email_confirmed_unique_email"),
        ("leads", "0009_lead_account"),
        ("scheduling", "0006_prospect_account"),
    ]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
