from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.utils.html import format_html

from .models import (
    Organization,
    OrganizationMembership,
    OrganizationDocument,
    FoodDonation,
    FoodRequest,
    Notification,
)


class OrganizationAdminForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = "__all__"

    def clean_verification_status(self):
        status = self.cleaned_data.get("verification_status")

        if status == Organization.VerificationStatus.APPROVED:
            if not self.instance.pk:
                raise ValidationError(
                    "Save the organization and upload/approve documents before setting status to Approved."
                )

            documents = self.instance.documents.all()

            if not documents.exists():
                raise ValidationError(
                    "Cannot approve this organization because no verification documents have been uploaded."
                )

            if documents.exclude(
                verification_status=OrganizationDocument.DocumentStatus.APPROVED
            ).exists():
                raise ValidationError(
                    "Cannot approve this organization because one or more documents are not approved yet."
                )

        return status


class OrganizationDocumentInline(admin.TabularInline):
    model = OrganizationDocument
    extra = 0
    fields = (
        "document_name",
        "document_file",
        "verification_status",
        "admin_remarks",
        "uploaded_at",
    )
    readonly_fields = ("uploaded_at",)


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    form = OrganizationAdminForm

    list_display = (
        "name",
        "organization_type",
        "city",
        "verification_status",
        "created_at",
    )

    list_filter = (
        "verification_status",
        "organization_type",
        "city",
    )

    search_fields = (
        "name",
        "email",
        "registration_number",
        "phone",
    )

    readonly_fields = ("created_at", "updated_at")

    inlines = [OrganizationDocumentInline]

    actions = (
        "approve_organizations",
        "reject_organizations",
    )

    @admin.action(description="Approve selected organizations")
    def approve_organizations(self, request, queryset):
        approved = 0
        skipped = 0

        for organization in queryset:
            documents = organization.documents.all()

            if not documents.exists():
                skipped += 1
                continue

            if documents.exclude(
                verification_status="APPROVED"
            ).exists():
                skipped += 1
                continue

            organization.verification_status = "APPROVED"
            organization.save()

            approved += 1

        self.message_user(
            request,
            f"{approved} organizations approved. {skipped} skipped.",
            messages.SUCCESS if approved else messages.WARNING,
        )

    @admin.action(description="Reject selected organizations")
    def reject_organizations(self, request, queryset):
        updated = queryset.update(verification_status="REJECTED")
        self.message_user(
            request,
            f"{updated} organizations rejected.",
            messages.WARNING,
        )


@admin.register(OrganizationDocument)
class OrganizationDocumentAdmin(admin.ModelAdmin):
    list_display = (
        "document_name",
        "organization",
        "verification_status",
        "uploaded_at",
        "open_document",
    )

    list_filter = (
        "verification_status",
        "organization__organization_type",
    )

    search_fields = (
        "document_name",
        "organization__name",
    )

    readonly_fields = ("uploaded_at",)

    @admin.display(description="View document")
    def open_document(self, obj):
        if obj.document_file:
            return format_html(
                '<a href="{}" target="_blank">Open document</a>',
                obj.document_file.url,
            )
        return "No file"


@admin.register(OrganizationMembership)
class OrganizationMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "organization", "role", "joined_at")
    list_filter = ("role",)
    search_fields = ("user__username", "organization__name")


@admin.register(FoodDonation)
class FoodDonationAdmin(admin.ModelAdmin):
    list_display = (
        "food_name",
        "ngo",
        "category",
        "quantity",
        "status",
        "available_until",
    )
    list_filter = ("category", "status")
    search_fields = ("food_name", "ngo__name")


@admin.register(FoodRequest)
class FoodRequestAdmin(admin.ModelAdmin):
    list_display = (
        "donation",
        "recipient",
        "requested_quantity",
        "status",
        "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = (
        "donation__food_name",
        "recipient__name",
        "donation__ngo__name",
    )
    readonly_fields = (
        "delivery_otp",
        "delivery_proof",
        "created_at",
        "updated_at",
    )


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = (
        "organization",
        "title",
        "is_read",
        "created_at",
    )
    list_filter = ("is_read", "created_at")
    search_fields = ("organization__name", "title", "message")
