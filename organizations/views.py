from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.crypto import get_random_string
from secrets import compare_digest
from django.core.mail import send_mail
from django.conf import settings
from .forms import FoodDonationForm
from .models import (
    Organization,
    OrganizationMembership,
    FoodDonation,
    FoodRequest,
    Notification,
    DonorOffer,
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


def donate_food_public(request):
    if request.method == "POST":
        offer = DonorOffer.objects.create(
            donor_name=request.POST.get("donor_name"),
            donor_phone=request.POST.get("donor_phone"),
            donor_email=request.POST.get("donor_email", ""),
            food_name=request.POST.get("food_name"),
            category=request.POST.get("category", "COOKED"),
            quantity=request.POST.get("quantity"),
            quantity_unit=request.POST.get("quantity_unit", "servings"),
            pickup_address=request.POST.get("pickup_address"),
            city=request.POST.get("city"),
            available_until=request.POST.get("available_until"),
            notes=request.POST.get("notes", ""),
            food_image=request.FILES.get("food_image"),
        )

        approved_ngos = Organization.objects.filter(
            organization_type=Organization.OrganizationType.NGO,
            verification_status=Organization.VerificationStatus.APPROVED,
        )
        for ngo in approved_ngos:
            Notification.objects.create(
                organization=ngo,
                title=f"New Donor Offer: {offer.food_name}",
                message=(
                    f"{offer.donor_name} ({offer.donor_phone}) has {offer.quantity} "
                    f"{offer.quantity_unit} of {offer.food_name} available in {offer.city}."
                ),
            )

        return render(request, "organizations/donate_success.html", {"offer": offer})

    return render(request, "organizations/donate_food_public.html")


@login_required
def accept_donor_offer(request, offer_id):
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
        offer = get_object_or_404(
            DonorOffer.objects.select_for_update(),
            pk=offer_id,
            status=DonorOffer.OfferStatus.PENDING,
        )

        otp = get_random_string(length=6, allowed_chars="0123456789")
        offer.status = DonorOffer.OfferStatus.ACCEPTED
        offer.accepted_by_ngo = membership.organization
        offer.pickup_otp = otp
        offer.save()

    if offer.donor_email:
        send_mail(
            subject=f'Donation Accepted: {offer.food_name} (Pickup OTP: {otp})',
            message=(
                f'Hi {offer.donor_name},\n\n'
                f'{membership.organization.name} has accepted your surplus food offer '
                f'({offer.quantity} {offer.quantity_unit} of {offer.food_name}).\n\n'
                f'Your Pickup OTP: {otp}\n'
                f'Please share this OTP with the NGO volunteer when they pick up the food.\n\n'
                f'NGO Contact Details:\n'
                f'Phone: {membership.organization.phone}\n'
                f'Email: {membership.organization.email}\n\n'
                f'Thank you for sharing meals with FoodBridge!'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[offer.donor_email],
            fail_silently=True,
        )

    messages.success(
        request,
        f"Accepted '{offer.food_name}'! Pickup OTP emailed to {offer.donor_email or 'donor'}. Enter it after pickup to list the food."
    )
    return redirect("/accounts/ngo-dashboard/")


@login_required
def confirm_donor_pickup(request, offer_id):
    if request.method != "POST":
        return redirect("/accounts/ngo-dashboard/")

    membership = OrganizationMembership.objects.filter(
        user=request.user,
        organization__organization_type="NGO",
        organization__verification_status="APPROVED"
    ).select_related("organization").first()

    if not membership:
        return redirect("/accounts/pending/")

    entered_otp = request.POST.get("pickup_otp", "").strip()

    with transaction.atomic():
        offer = get_object_or_404(
            DonorOffer.objects.select_for_update(),
            pk=offer_id,
            accepted_by_ngo=membership.organization,
            status=DonorOffer.OfferStatus.ACCEPTED,
        )

        if not offer.pickup_otp or not compare_digest(entered_otp, offer.pickup_otp):
            messages.error(request, "Incorrect Pickup OTP.")
            return redirect("/accounts/ngo-dashboard/")

        offer.status = DonorOffer.OfferStatus.PICKED_UP
        offer.pickup_otp = ""
        offer.save()

        # Only list the food for recipients after pickup OTP is verified
        FoodDonation.objects.create(
            ngo=membership.organization,
            food_name=offer.food_name,
            category=offer.category,
            description=f"Donated by {offer.donor_name} ({offer.donor_phone}). {offer.notes}".strip(),
            quantity=offer.quantity,
            quantity_unit=offer.quantity_unit,
            prepared_at=timezone.now(),
            available_until=offer.available_until,
            status=FoodDonation.DonationStatus.AVAILABLE,
        )

    messages.success(
        request,
        f"Pickup confirmed for '{offer.food_name}' from {offer.donor_name}! It is now live for recipients."
    )
    return redirect("/accounts/ngo-dashboard/")
