from django.conf import settings
from django.db import models
from django.db.models import Q


class DocumentQuerySet(models.QuerySet):
    def visible_to(self, user):
        if user.is_tutor:
            return self
        return self.filter(student=user)


class Document(models.Model):
    """A shared lesson document between the tutor and one student.

    The live content is a Yjs document (CRDT) stored as binary in `yjs_state`.
    `text_snapshot` is a plain-text copy kept up to date for search and previews
    (and handy as ML input later).
    """

    title = models.CharField(max_length=200)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="documents")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_documents"
    )
    lesson_date = models.DateField(null=True, blank=True)
    pinned = models.BooleanField(default=False, help_text="Keep at the top of the list (e.g. a running vocab list).")
    archived = models.BooleanField(default=False)
    yjs_state = models.BinaryField(blank=True, default=b"")
    text_snapshot = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = DocumentQuerySet.as_manager()

    class Meta:
        ordering = ["-pinned", "-lesson_date", "-created_at"]

    def __str__(self):
        return self.title

    def can_access(self, user):
        return user.is_authenticated and (user.is_tutor or self.student_id == user.id)

    @property
    def room_name(self):
        return f"doc-{self.pk}"

    @property
    def preview(self):
        text = " ".join(self.text_snapshot.split())
        return text[:160] + ("…" if len(text) > 160 else "")

    @staticmethod
    def search(qs, term):
        return qs.filter(Q(title__icontains=term) | Q(text_snapshot__icontains=term))
