
from django.db import models
from django.contrib.auth.models import User


class Organization(models.Model):

    class OrganizationType(models.TextChoices):
        NGO = 'NGO', 'NGO'
        RECIPIENT = 'RECIPIENT', 'Recipient Organization'

    class RecipientCategory(models.TextChoices):
        OLD_AGE_HOME = 'OLD_AGE_HOME', 'Old-age Home'
        ORPHANAGE = 'ORPHANAGE', 'Orphanage'
        SHELTER = 'SHELTER', 'Shelter'
        CHARITY = 'CHARITY', 'Charitable Institution'
        OTHER = 'OTHER', 'Other'

    class VerificationStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    name = models.CharField(max_length=200)

    organization_type = models.CharField(
        max_length=20,
        choices=OrganizationType.choices
    )

    recipient_category = models.CharField(
        max_length=30,
        choices=RecipientCategory.choices,
        blank=True
    )

    registration_number = models.CharField(
        max_length=100,
        unique=True
    )

    email = models.EmailField()
    phone = models.CharField(max_length=15)
    address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    pincode = models.CharField(max_length=10)

    verification_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING
    )

    admin_remarks = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class OrganizationMembership(models.Model):

    class Role(models.TextChoices):
        OWNER = 'OWNER', 'Owner'
        MANAGER = 'MANAGER', 'Manager'
        STAFF = 'STAFF', 'Staff'

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='organization_memberships'
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='members'
    )

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STAFF
    )

    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'organization'],
                name='unique_user_organization'
            )
        ]

    def __str__(self):
        return f'{self.user.username} - {self.organization.name}'


class OrganizationDocument(models.Model):

    class DocumentStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='documents'
    )

    document_name = models.CharField(max_length=150)

    document_file = models.FileField(
        upload_to='organization_documents/'
    )

    verification_status = models.CharField(
        max_length=20,
        choices=DocumentStatus.choices,
        default=DocumentStatus.PENDING
    )

    admin_remarks = models.TextField(blank=True)

    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.document_name


class FoodDonation(models.Model):

    class FoodCategory(models.TextChoices):
        COOKED = 'COOKED', 'Cooked Food'
        PACKAGED = 'PACKAGED', 'Packaged Food'
        RAW = 'RAW', 'Raw Food'
        BAKERY = 'BAKERY', 'Bakery Items'
        OTHER = 'OTHER', 'Other'

    class DonationStatus(models.TextChoices):
        AVAILABLE = 'AVAILABLE', 'Available'
        RESERVED = 'RESERVED', 'Reserved'
        COMPLETED = 'COMPLETED', 'Completed'
        EXPIRED = 'EXPIRED', 'Expired'

    ngo = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='food_donations'
    )

    food_name = models.CharField(max_length=200)

    category = models.CharField(
        max_length=20,
        choices=FoodCategory.choices
    )

    description = models.TextField(blank=True)

    quantity = models.PositiveIntegerField()
    quantity_unit = models.CharField(max_length=30, default='servings')

    prepared_at = models.DateTimeField()
    available_until = models.DateTimeField()

    status = models.CharField(
        max_length=20,
        choices=DonationStatus.choices,
        default=DonationStatus.AVAILABLE
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.food_name} - {self.ngo.name}'


class FoodRequest(models.Model):

    class RequestStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        REJECTED = 'REJECTED', 'Rejected'
        DELIVERED = 'DELIVERED', 'Delivered'

    donation = models.ForeignKey(
        FoodDonation,
        on_delete=models.CASCADE,
        related_name='food_requests'
    )

    recipient = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='food_requests'
    )

    requested_quantity = models.PositiveIntegerField()

    status = models.CharField(
    max_length=20,
    choices=RequestStatus.choices,
    default='PENDING'
)

    delivery_otp = models.CharField(
        max_length=6,
        blank=True
    )

    delivery_proof = models.FileField(
        upload_to='delivery_proofs/',
        blank=True,
        null=True
    )

    ngo_remarks = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.recipient.name} - {self.donation.food_name}'


class Notification(models.Model):

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name='notifications'
    )

    food_request = models.ForeignKey(
        FoodRequest,
        on_delete=models.CASCADE,
        related_name='notifications',
        blank=True,
        null=True
    )

    title = models.CharField(max_length=200)
    message = models.TextField()

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.organization.name} - {self.title}'
class DonorOffer(models.Model):

    class OfferStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending Pickup'
        ACCEPTED = 'ACCEPTED', 'Accepted by NGO'
        PICKED_UP = 'PICKED_UP', 'Picked Up'
        CANCELLED = 'CANCELLED', 'Cancelled'

    donor_name = models.CharField(max_length=150)
    donor_phone = models.CharField(max_length=15)
    donor_email = models.EmailField(blank=True)

    food_name = models.CharField(max_length=200)
    category = models.CharField(
        max_length=20,
        choices=FoodDonation.FoodCategory.choices,
        default=FoodDonation.FoodCategory.COOKED
    )
    quantity = models.PositiveIntegerField()
    quantity_unit = models.CharField(max_length=30, default='servings')

    pickup_address = models.TextField()
    city = models.CharField(max_length=100)
    available_until = models.DateTimeField()
    notes = models.TextField(blank=True)
    food_image = models.ImageField(
        upload_to="donor_food_photos/",
        blank=True,
        null=True,
    )
    pickup_otp = models.CharField(
        max_length=6,
        blank=True,
        default="",
    )


    accepted_by_ngo = models.ForeignKey(
        Organization,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='accepted_donor_offers'
    )

    status = models.CharField(
        max_length=20,
        choices=OfferStatus.choices,
        default=OfferStatus.PENDING
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.food_name} by {self.donor_name}'

