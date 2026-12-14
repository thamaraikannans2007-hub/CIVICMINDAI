"""Domain-wide enumerations shared by every Civic Mind AI app."""

from django.db import models


class Role(models.TextChoices):
    CITIZEN = "CITIZEN", "Citizen"
    OFFICER = "OFFICER", "Government Officer"
    DEPARTMENT_ADMIN = "DEPARTMENT_ADMIN", "Department Admin"
    SUPER_ADMIN = "SUPER_ADMIN", "Super Admin"


class ComplaintCategory(models.TextChoices):
    ROAD_AND_POTHOLE = "ROAD_AND_POTHOLE", "Road and pothole problems"
    GARBAGE_MANAGEMENT = "GARBAGE_MANAGEMENT", "Garbage management"
    WATER_SUPPLY = "WATER_SUPPLY", "Water supply"
    DRAINAGE_AND_SEWAGE = "DRAINAGE_AND_SEWAGE", "Drainage and sewage"
    STREETLIGHT = "STREETLIGHT", "Streetlight problems"
    PUBLIC_SANITATION = "PUBLIC_SANITATION", "Public sanitation"
    ELECTRICITY_INFRASTRUCTURE = "ELECTRICITY_INFRASTRUCTURE", "Electricity-related civic infrastructure"
    PUBLIC_PROPERTY_DAMAGE = "PUBLIC_PROPERTY_DAMAGE", "Public property damage"
    ILLEGAL_DUMPING = "ILLEGAL_DUMPING", "Illegal dumping"
    OTHER_CIVIC = "OTHER_CIVIC", "Other civic problems"


class DepartmentCode(models.TextChoices):
    MUNICIPAL_CORPORATION = "MUNICIPAL_CORPORATION", "Municipal Corporation"
    ROAD_MAINTENANCE = "ROAD_MAINTENANCE", "Road Maintenance Department"
    WATER_SUPPLY = "WATER_SUPPLY", "Water Supply Department"
    SANITATION = "SANITATION", "Sanitation Department"
    ELECTRICITY = "ELECTRICITY", "Electricity Department"
    DRAINAGE = "DRAINAGE", "Drainage Department"
    PUBLIC_HEALTH = "PUBLIC_HEALTH", "Public Health Department"


#: Domain knowledge used as the routing model's prior / deterministic fallback.
CATEGORY_DEPARTMENT_MAP = {
    ComplaintCategory.ROAD_AND_POTHOLE: DepartmentCode.ROAD_MAINTENANCE,
    ComplaintCategory.GARBAGE_MANAGEMENT: DepartmentCode.SANITATION,
    ComplaintCategory.WATER_SUPPLY: DepartmentCode.WATER_SUPPLY,
    ComplaintCategory.DRAINAGE_AND_SEWAGE: DepartmentCode.DRAINAGE,
    ComplaintCategory.STREETLIGHT: DepartmentCode.ELECTRICITY,
    ComplaintCategory.PUBLIC_SANITATION: DepartmentCode.SANITATION,
    ComplaintCategory.ELECTRICITY_INFRASTRUCTURE: DepartmentCode.ELECTRICITY,
    ComplaintCategory.PUBLIC_PROPERTY_DAMAGE: DepartmentCode.MUNICIPAL_CORPORATION,
    ComplaintCategory.ILLEGAL_DUMPING: DepartmentCode.SANITATION,
    ComplaintCategory.OTHER_CIVIC: DepartmentCode.MUNICIPAL_CORPORATION,
}


class ComplaintStatus(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Complaint Submitted"
    AI_PROCESSED = "AI_PROCESSED", "AI Processing"
    DEPARTMENT_ASSIGNED = "DEPARTMENT_ASSIGNED", "Department Assigned"
    OFFICER_ASSIGNED = "OFFICER_ASSIGNED", "Officer Assigned"
    ACCEPTED = "ACCEPTED", "Officer Accepted"
    INVESTIGATION = "INVESTIGATION", "Investigation Started"
    RESOLUTION_SUBMITTED = "RESOLUTION_SUBMITTED", "Resolution Evidence Submitted"
    AI_VERIFIED = "AI_VERIFIED", "AI Verification"
    ADDITIONAL_WORK_REQUESTED = "ADDITIONAL_WORK_REQUESTED", "Additional Work Requested"
    COMPLETED = "COMPLETED", "Completed"
    REOPENED = "REOPENED", "Reopened"
    REJECTED = "REJECTED", "Rejected"


#: Ordered lifecycle used by the citizen tracking timeline.
TRACKING_STAGES = [
    ComplaintStatus.SUBMITTED,
    ComplaintStatus.AI_PROCESSED,
    ComplaintStatus.DEPARTMENT_ASSIGNED,
    ComplaintStatus.OFFICER_ASSIGNED,
    ComplaintStatus.INVESTIGATION,
    ComplaintStatus.RESOLUTION_SUBMITTED,
    ComplaintStatus.AI_VERIFIED,
    ComplaintStatus.COMPLETED,
]

STATUS_ORDER = {status: index for index, status in enumerate(ComplaintStatus.values)}


class Priority(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"
    CRITICAL = "CRITICAL", "Critical"


class VerificationStatus(models.TextChoices):
    VERIFIED_RESOLVED = "VERIFIED_RESOLVED", "Verified Resolved"
    LIKELY_RESOLVED = "LIKELY_RESOLVED", "Likely Resolved"
    NOT_RESOLVED = "NOT_RESOLVED", "Not Resolved"
    INCONCLUSIVE = "INCONCLUSIVE", "Inconclusive"
    REQUIRES_REVIEW = "REQUIRES_REVIEW", "Requires Human Review"


class VerificationDecision(models.TextChoices):
    PENDING = "PENDING", "Pending Officer Review"
    APPROVED = "APPROVED", "Resolution Approved"
    ADDITIONAL_WORK = "ADDITIONAL_WORK", "Additional Work Requested"
    REJECTED = "REJECTED", "Resolution Rejected"


class ImageKind(models.TextChoices):
    CITIZEN = "CITIZEN", "Citizen Complaint Photo"
    RESOLUTION = "RESOLUTION", "Government Resolution Photo"
    DOCUMENT = "DOCUMENT", "Supporting Document"


class NotificationType(models.TextChoices):
    COMPLAINT_SUBMITTED = "COMPLAINT_SUBMITTED", "Complaint Submitted"
    DEPARTMENT_ASSIGNED = "DEPARTMENT_ASSIGNED", "Department Assigned"
    OFFICER_ASSIGNED = "OFFICER_ASSIGNED", "Officer Assigned"
    COMPLAINT_ACCEPTED = "COMPLAINT_ACCEPTED", "Complaint Accepted"
    INVESTIGATION_STARTED = "INVESTIGATION_STARTED", "Investigation Started"
    STATUS_CHANGED = "STATUS_CHANGED", "Status Changed"
    RESOLUTION_UPLOADED = "RESOLUTION_UPLOADED", "Resolution Evidence Uploaded"
    AI_VERIFICATION_COMPLETED = "AI_VERIFICATION_COMPLETED", "AI Verification Completed"
    ADDITIONAL_WORK_REQUESTED = "ADDITIONAL_WORK_REQUESTED", "Additional Work Requested"
    COMPLAINT_COMPLETED = "COMPLAINT_COMPLETED", "Complaint Completed"
    COMPLAINT_REOPENED = "COMPLAINT_REOPENED", "Complaint Reopened"
    CITIZEN_FEEDBACK = "CITIZEN_FEEDBACK", "Citizen Feedback"
    RESOLUTION_APPROVAL_PENDING = "RESOLUTION_APPROVAL_PENDING", "Resolution Approval Pending"
    CRITICAL_COMPLAINT = "CRITICAL_COMPLAINT", "Critical Complaint"


#: Valid state machine for complaint transitions (enforced in services, not the UI).
ALLOWED_TRANSITIONS = {
    ComplaintStatus.SUBMITTED: {ComplaintStatus.AI_PROCESSED, ComplaintStatus.REJECTED},
    ComplaintStatus.AI_PROCESSED: {
        ComplaintStatus.DEPARTMENT_ASSIGNED,
        ComplaintStatus.REJECTED,
    },
    ComplaintStatus.DEPARTMENT_ASSIGNED: {
        ComplaintStatus.OFFICER_ASSIGNED,
        ComplaintStatus.REJECTED,
    },
    ComplaintStatus.OFFICER_ASSIGNED: {
        ComplaintStatus.ACCEPTED,
        ComplaintStatus.OFFICER_ASSIGNED,
        ComplaintStatus.REJECTED,
    },
    ComplaintStatus.ACCEPTED: {ComplaintStatus.INVESTIGATION, ComplaintStatus.REJECTED},
    ComplaintStatus.INVESTIGATION: {
        ComplaintStatus.RESOLUTION_SUBMITTED,
        ComplaintStatus.ADDITIONAL_WORK_REQUESTED,
        ComplaintStatus.REJECTED,
    },
    ComplaintStatus.RESOLUTION_SUBMITTED: {ComplaintStatus.AI_VERIFIED},
    ComplaintStatus.AI_VERIFIED: {
        ComplaintStatus.COMPLETED,
        ComplaintStatus.ADDITIONAL_WORK_REQUESTED,
        ComplaintStatus.REJECTED,
    },
    ComplaintStatus.ADDITIONAL_WORK_REQUESTED: {
        ComplaintStatus.INVESTIGATION,
        ComplaintStatus.RESOLUTION_SUBMITTED,
    },
    ComplaintStatus.COMPLETED: {ComplaintStatus.REOPENED},
    ComplaintStatus.REOPENED: {
        ComplaintStatus.INVESTIGATION,
        ComplaintStatus.OFFICER_ASSIGNED,
        ComplaintStatus.DEPARTMENT_ASSIGNED,
    },
    ComplaintStatus.REJECTED: {ComplaintStatus.REOPENED},
}

#: Complaint categories whose resolution legally requires photographic evidence.
EVIDENCE_REQUIRED_CATEGORIES = {
    ComplaintCategory.ROAD_AND_POTHOLE,
    ComplaintCategory.GARBAGE_MANAGEMENT,
    ComplaintCategory.DRAINAGE_AND_SEWAGE,
    ComplaintCategory.STREETLIGHT,
    ComplaintCategory.PUBLIC_SANITATION,
    ComplaintCategory.PUBLIC_PROPERTY_DAMAGE,
    ComplaintCategory.ILLEGAL_DUMPING,
}
