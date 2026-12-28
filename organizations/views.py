from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.crypto import get_random_string
from secrets import compare_digest

from .forms import FoodDonationForm
from .models import (
    OrganizationMembership,
    FoodDonation,
    FoodRequest,
    Notification,
)


def _get_committed_quantity(donation):
    """Total quantity already approved or delivered for a donation."""
    return (
        FoodRequest.objects.filter(
            donation=donation,
            status__in=["APPROVED", "DELIVERED"],
        ).aggregate(total=Sum("requested_quantity"))["total"]
        or 0
    )


@login_required
def create_food_donation(request):
    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="NGO",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    if request.method == "POST":
        form = FoodDonationForm(request.POST)

        if form.is_valid():
            donation = form.save(commit=False)
            donation.ngo = membership.organization
            donation.save()

            messages.success(request, "Food donation created successfully!")
            return redirect("/accounts/ngo-dashboard/")
    else:
        form = FoodDonationForm()

    return render(
        request,
        "organizations/create_donation.html",
        {"form": form}
    )


@login_required
def available_food(request):
    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="RECIPIENT",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    raw_donations = FoodDonation.objects.filter(
        status="AVAILABLE",
        available_until__gt=timezone.now(),
        ngo__organization_type="NGO",
        ngo__verification_status="APPROVED"
    ).select_related("ngo").order_by("-created_at")

    donations = []
    for donation in raw_donations:
        committed_quantity = _get_committed_quantity(donation)
        donation.remaining_quantity = max(donation.quantity - committed_quantity, 0)
        if donation.remaining_quantity > 0:
            donations.append(donation)

    return render(
        request,
        "organizations/available_food.html",
        {
            "organization": membership.organization,
            "donations": donations,
        }
    )



@login_required
def request_food(request, donation_id):
    if request.method != "POST":
        return redirect("/organizations/available-food/")

    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="RECIPIENT",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    try:
        requested_quantity = int(request.POST.get("quantity", 0))
    except (TypeError, ValueError):
        requested_quantity = 0

    if requested_quantity <= 0:
        messages.error(request, "Enter a valid quantity.")
        return redirect("/organizations/available-food/")

    with transaction.atomic():
        donation = get_object_or_404(
            FoodDonation.objects.select_for_update(),
            pk=donation_id,
            status="AVAILABLE",
            available_until__gt=timezone.now(),
            ngo__verification_status="APPROVED",
            ngo__organization_type="NGO",
        )

        committed_quantity = _get_committed_quantity(donation)
        remaining = donation.quantity - committed_quantity

        if requested_quantity > remaining:
            messages.error(
                request,
                f"Only {remaining} {donation.quantity_unit} remain available."
            )
            return redirect("/organizations/available-food/")

        food_request = FoodRequest.objects.create(
            donation=donation,
            recipient=membership.organization,
            requested_quantity=requested_quantity,
        )

        Notification.objects.create(
            organization=donation.ngo,
            food_request=food_request,
            title="New food request",
            message=(
                f"{membership.organization.name} requested "
                f"{requested_quantity} {donation.quantity_unit} "
                f"of {donation.food_name}."
            )
        )

    messages.success(request, "Food request submitted successfully!")
    return redirect("/organizations/available-food/")


@login_required
def update_food_request(request, request_id):
    if request.method != "POST":
        return redirect("/accounts/ngo-dashboard/")

    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="NGO",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    with transaction.atomic():
        food_request = get_object_or_404(
            FoodRequest.objects.select_for_update().select_related(
                "donation", "recipient"
            ),
            pk=request_id,
            donation__ngo=membership.organization
        )

        if food_request.status != "PENDING":
            messages.error(request, "This request has already been processed.")
            return redirect("/accounts/ngo-dashboard/")

        action = request.POST.get("action")
        remarks = request.POST.get("ngo_remarks", "").strip()

        if action == "approve":
            committed_quantity = _get_committed_quantity(food_request.donation)
            remaining = food_request.donation.quantity - committed_quantity

            if food_request.requested_quantity > remaining:
                messages.error(
                    request,
                    f"Only {remaining} {food_request.donation.quantity_unit} remain available."
                )
                return redirect("/accounts/ngo-dashboard/")

            food_request.status = "APPROVED"
            food_request.ngo_remarks = remarks
            food_request.delivery_otp = get_random_string(
                length=6,
                allowed_chars="0123456789"
            )
            food_request.save()

            Notification.objects.create(
                organization=food_request.recipient,
                food_request=food_request,
                title="Food request approved!",
                message=(
                    f"Your request for {food_request.requested_quantity} "
                    f"{food_request.donation.quantity_unit} of "
                    f"{food_request.donation.food_name} has been approved "
                    f"by {membership.organization.name}."
                )
            )

            messages.success(request, "Food request approved!")

        elif action == "reject":
            food_request.status = "REJECTED"
            food_request.ngo_remarks = remarks
            food_request.save()

            Notification.objects.create(
                organization=food_request.recipient,
                food_request=food_request,
                title="Food request rejected",
                message=(
                    f"Your request for {food_request.donation.food_name} "
                    f"was rejected by {membership.organization.name}."
                )
            )

            messages.success(request, "Food request rejected!")

        else:
            messages.error(request, "Invalid action.")

    return redirect("/accounts/ngo-dashboard/")


@login_required
def confirm_delivery(request, request_id):
    if request.method != "POST":
        return redirect("/accounts/ngo-dashboard/")

    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="NGO",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    entered_otp = request.POST.get("otp", "").strip()
    proof = request.FILES.get("delivery_proof")

    if not entered_otp or not proof:
        messages.error(
            request,
            "Both OTP and delivery proof are required."
        )
        return redirect("/accounts/ngo-dashboard/")

    if proof.size > 5 * 1024 * 1024:
        messages.error(request, "Delivery proof must be under 5 MB.")
        return redirect("/accounts/ngo-dashboard/")

    if proof.content_type not in ["image/jpeg", "image/png", "image/webp"]:
        messages.error(
            request,
            "Upload a JPG, PNG or WEBP delivery photo."
        )
        return redirect("/accounts/ngo-dashboard/")

    with transaction.atomic():
        food_request = get_object_or_404(
            FoodRequest.objects.select_for_update().select_related(
                "donation", "recipient"
            ),
            pk=request_id,
            donation__ngo=membership.organization,
            status="APPROVED"
        )

        if not food_request.delivery_otp or not compare_digest(
            entered_otp,
            food_request.delivery_otp
        ):
            messages.error(request, "Incorrect delivery OTP.")
            return redirect("/accounts/ngo-dashboard/")

        food_request.delivery_proof = proof
        food_request.status = "DELIVERED"
        food_request.delivery_otp = ""
        food_request.save()

        delivered_quantity = (
            FoodRequest.objects.filter(
                donation=food_request.donation,
                status="DELIVERED",
            ).aggregate(total=Sum("requested_quantity"))["total"]
            or 0
        )
        if delivered_quantity >= food_request.donation.quantity:
            food_request.donation.status = "COMPLETED"
            food_request.donation.save(update_fields=["status"])

        Notification.objects.create(
            organization=food_request.recipient,
            food_request=food_request,
            title="Food delivered successfully!",
            message=(
                f"{food_request.donation.food_name} has been delivered "
                f"by {membership.organization.name}."
            )
        )

    messages.success(request, "Delivery confirmed successfully!")
    return redirect("/accounts/ngo-dashboard/")


@login_required
def my_donations(request):
    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="NGO",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    donations = FoodDonation.objects.filter(
        ngo=membership.organization
    ).order_by("-created_at")

    return render(
        request,
        "organizations/my_donations.html",
        {
            "organization": membership.organization,
            "donations": donations,
        }
    )


@login_required
def donation_history(request):
    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="NGO",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    donations = FoodDonation.objects.filter(
        ngo=membership.organization,
        food_requests__status="DELIVERED"
    ).distinct().order_by("-created_at")

    return render(
        request,
        "organizations/donation_history.html",
        {
            "organization": membership.organization,
            "donations": donations,
        }
    )
