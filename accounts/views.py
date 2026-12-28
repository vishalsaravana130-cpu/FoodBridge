from django.shortcuts import get_object_or_404, render, redirect
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.contrib.auth.decorators import login_required, user_passes_test

from .forms import OrganizationRegistrationForm
from organizations.models import (
    DonorOffer,
    Organization,
    OrganizationMembership,
    Notification,
    FoodRequest,
)


def register_organization(request):
    if request.method == "POST":
        form = OrganizationRegistrationForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                user = form.save()

                organization = Organization.objects.create(
                    name=form.cleaned_data["organization_name"],
                    organization_type=form.cleaned_data["organization_type"],
                    recipient_category=form.cleaned_data["recipient_category"],
                    registration_number=form.cleaned_data["registration_number"],
                    email=form.cleaned_data["email"],
                    phone=form.cleaned_data["phone"],
                    address=form.cleaned_data["address"],
                    city=form.cleaned_data["city"],
                    state=form.cleaned_data["state"],
                    pincode=form.cleaned_data["pincode"],
                    verification_status="PENDING",
                )

                OrganizationMembership.objects.create(
                    user=user,
                    organization=organization,
                    role="OWNER",
                )

            messages.success(
                request,
                "Registration successful! Await admin verification."
            )

            login(request, user)
            return redirect("/accounts/pending/")

    else:
        form = OrganizationRegistrationForm()

    return render(request, "accounts/register.html", {"form": form})


def login_view(request):
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password")

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is None:
            messages.error(request, "Invalid username or password.")
            return render(request, "accounts/login.html")

        # Redirect admins/superusers straight to the custom admin dashboard
        if user.is_superuser or user.is_staff:
            login(request, user)
            return redirect("/accounts/admin-dashboard/")

        membership = (
            OrganizationMembership.objects
            .select_related("organization")
            .filter(user=user)
            .first()
        )

        if membership is None:
            messages.error(
                request,
                "No organization is linked to this account. "
                "Please contact the administrator."
            )
            return render(request, "accounts/login.html")

        organization = membership.organization

        if organization.verification_status != "APPROVED":
            login(request, user)
            return redirect("/accounts/pending/")

        login(request, user)

        if organization.organization_type == "NGO":
            return redirect("/accounts/ngo-dashboard/")

        elif organization.organization_type == "RECIPIENT":
            return redirect("/accounts/recipient-dashboard/")

        messages.error(request, "Unknown organization type.")
        return render(request, "accounts/login.html")

    return render(request, "accounts/login.html")


@login_required
def pending_approval(request):
    membership = OrganizationMembership.objects.filter(
        user=request.user
    ).select_related("organization").first()

    if not membership:
        return redirect("/")

    organization = membership.organization

    if organization.verification_status == "APPROVED":
        if organization.organization_type == "NGO":
            return redirect("/accounts/ngo-dashboard/")
        elif organization.organization_type == "RECIPIENT":
            return redirect("/accounts/recipient-dashboard/")

    return render(
        request,
        "accounts/pending.html",
        {"organization": organization}
    )


@login_required
def ngo_dashboard(request):
    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="NGO",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    organization = membership.organization

    notifications = Notification.objects.filter(
        organization=organization
    ).order_by("-created_at")

    donor_offers = DonorOffer.objects.filter(
        status=DonorOffer.OfferStatus.PENDING
    ).order_by("-created_at")

    accepted_donor_offers = DonorOffer.objects.filter(
        accepted_by_ngo=organization,
        status=DonorOffer.OfferStatus.ACCEPTED,
    ).order_by("-created_at")

    return render(
        request,
        "accounts/NGO_dashboard.html",
        {
            "donor_offers": donor_offers,
            "accepted_donor_offers": accepted_donor_offers,
            "organization": organization,
            "notifications": notifications,
            "unread_count": notifications.filter(is_read=False).count(),
        }
    )


@login_required
def recipient_dashboard(request):
    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="RECIPIENT",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    organization = membership.organization

    notifications = Notification.objects.filter(
        organization=organization
    ).order_by("-created_at")

    approved_requests = FoodRequest.objects.filter(
        recipient=organization,
        status="APPROVED"
    ).select_related("donation", "donation__ngo").order_by("-created_at")

    return render(
        request,
        "accounts/recipient_dashboard.html",
        {
            "organization": organization,
            "notifications": notifications,
            "unread_count": notifications.filter(is_read=False).count(),
            "approved_requests": approved_requests,
        }
    )


@login_required
def my_requests(request):
    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="RECIPIENT",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    food_requests = FoodRequest.objects.filter(
        recipient=membership.organization
    ).select_related(
        "donation",
        "donation__ngo"
    ).order_by("-created_at")

    return render(
        request,
        "accounts/my_requests.html",
        {
            "organization": membership.organization,
            "food_requests": food_requests,
        }
    )


@login_required
def mark_notification_read(request, notification_id):
    if request.method != "POST":
        return redirect("/")

    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    notification = get_object_or_404(
        Notification,
        id=notification_id,
        organization=membership.organization
    )

    notification.is_read = True
    notification.save(update_fields=["is_read"])

    if membership.organization.organization_type == "NGO":
        return redirect("/accounts/ngo-dashboard/#notifications")

    return redirect("/accounts/recipient-dashboard/#notifications")


@login_required
def mark_all_notifications_read(request):
    if request.method != "POST":
        return redirect("/")

    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    Notification.objects.filter(
        organization=membership.organization,
        is_read=False
    ).update(is_read=True)

    if membership.organization.organization_type == "NGO":
        return redirect("/accounts/ngo-dashboard/#notifications")

    return redirect("/accounts/recipient-dashboard/#notifications")


@login_required
def recipient_delivery_tracking(request):
    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="RECIPIENT",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    deliveries = FoodRequest.objects.filter(
        recipient=membership.organization
    ).exclude(
        status="REJECTED"
    ).select_related(
        "donation", "donation__ngo"
    ).order_by("-updated_at")

    return render(
        request,
        "accounts/delivery_tracking.html",
        {
            "organization": membership.organization,
            "deliveries": deliveries,
        }
    )


@login_required
def recipient_donation_history(request):
    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="RECIPIENT",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    donations = FoodRequest.objects.filter(
        recipient=membership.organization,
        status="DELIVERED"
    ).select_related(
        "donation", "donation__ngo"
    ).order_by("-updated_at")

    return render(
        request,
        "accounts/recipient_donation_history.html",
        {
            "organization": membership.organization,
            "donations": donations,
        }
    )


@login_required
def logout_view(request):
    if request.method == "POST":
        logout(request)
        messages.success(request, "You have been logged out.")
        return redirect("login")
    return redirect("/")


def is_admin(user):
    return user.is_authenticated and (user.is_superuser or user.is_staff)


@user_passes_test(is_admin, login_url="login")
def admin_dashboard(request):
    pending_orgs = Organization.objects.filter(
        verification_status="PENDING"
    ).order_by("-id")

    other_orgs = Organization.objects.exclude(
        verification_status="PENDING"
    ).order_by("-id")

    donor_offers = DonorOffer.objects.select_related(
        "accepted_by_ngo"
    ).order_by("-created_at")

    delivered_requests = FoodRequest.objects.filter(
        status="DELIVERED"
    ).select_related("donation", "recipient").order_by("-id")

    return render(
        request,
        "accounts/admin_dashboard.html",
        {
            "pending_orgs": pending_orgs,
            "other_orgs": other_orgs,
            "donor_offers": donor_offers,
            "delivered_requests": delivered_requests,
        }
    )


@user_passes_test(is_admin, login_url="login")
def update_org_status(request, org_id, action):
    if request.method == "POST":
        organization = get_object_or_404(Organization, id=org_id)

        if action == "approve":
            organization.verification_status = "APPROVED"
            organization.save(update_fields=["verification_status"])
            messages.success(request, f"{organization.name} has been approved.")
        elif action == "reject":
            organization.verification_status = "REJECTED"
            organization.save(update_fields=["verification_status"])
            messages.warning(request, f"{organization.name} has been rejected.")

    return redirect("admin_dashboard")
