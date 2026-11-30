"""Management command to seed roles, policies, loan rules, settings, and demo data."""

from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import StaffProfile, User
from apps.accounts.services import ensure_default_roles
from apps.catalog.models import Author, Book, Category, ItemType
from apps.catalog.services import create_or_update_book
from apps.circulation.models import Loan
from apps.circulation.services import ensure_default_loan_rules, issue_book
from apps.core.services import ensure_default_settings
from apps.inventory.models import BookCopy
from apps.inventory.services import add_copies
from apps.members.models import Member, MemberType
from apps.members.services import ensure_default_policies, register_member
from apps.notifications.services import ensure_default_templates


ROLE_PERMISSIONS = {
    "Admin": "ALL",
    "Librarian": [
        "catalog.manage_catalog",
        "inventory.manage_inventory",
        "members.manage_members",
        "members.view_members",
        "circulation.issue_book",
        "circulation.return_book",
        "circulation.renew_book",
        "circulation.issue_reference_overnight",
        "payments.collect_payment",
        "fines.waive_fine",
        "fines.view_fines",
        "reading_room.manage_reading_room",
        "reservations.manage_reservations",
    ],
    "Circulation Clerk": [
        "members.manage_members",
        "members.view_members",
        "circulation.issue_book",
        "circulation.return_book",
        "circulation.renew_book",
        "payments.collect_payment",
        "fines.view_fines",
        "reading_room.manage_reading_room",
        "reservations.manage_reservations",
    ],
    "Cataloguer": [
        "catalog.manage_catalog",
        "inventory.manage_inventory",
    ],
    "Accountant": [
        "payments.collect_payment",
        "payments.verify_manual_upi",
        "payments.refund_deposit",
        "fines.waive_fine",
        "fines.view_fines",
    ],
    "Auditor": [
        "audit.view_audit_log",
        "members.view_members",
        "fines.view_fines",
    ],
}


def _assign_role_permissions():
    ensure_default_roles()
    all_perms = list(Permission.objects.all())
    for role_name, perm_list in ROLE_PERMISSIONS.items():
        group = Group.objects.get(name=role_name)
        if perm_list == "ALL":
            group.permissions.set(all_perms)
        else:
            perms = []
            for code in perm_list:
                app_label, codename = code.split(".")
                p = Permission.objects.filter(
                    content_type__app_label=app_label, codename=codename
                ).first()
                if p:
                    perms.append(p)
            group.permissions.set(perms)


class Command(BaseCommand):
    help = "Seed default rules, roles, 15 demo books, 40 copies, demo staff and members."

    @transaction.atomic
    def handle(self, *args, **options):
        ensure_default_settings()
        ensure_default_policies()
        ensure_default_loan_rules()
        ensure_default_templates()
        _assign_role_permissions()

        admin, admin_created = User.objects.get_or_create(
            email="admin@library.com",
            defaults={
                "first_name": "System",
                "last_name": "Admin",
                "is_staff": True,
                "is_superuser": True,
                "is_active": True,
            },
        )
        # Note: an unsaved User defaults password to "", for which Django's
        # has_usable_password() returns True. Check `not admin.password` explicitly.
        if admin_created or not admin.password:
            admin.set_password("demo1234")
            admin.save()
        admin.groups.add(Group.objects.get(name="Admin"))

        staff_specs = [
            ("librarian@library.com", "Asha", "Rao", "EMP-101", "Librarian", "Librarian"),
            ("clerk@library.com", "Ravi", "Kumar", "EMP-102", "Circulation Clerk", "Circulation Clerk"),
            ("cataloguer@library.com", "Neha", "Shah", "EMP-103", "Cataloguer", "Cataloguer"),
            ("accountant@library.com", "Vikram", "Joshi", "EMP-104", "Accountant", "Accountant"),
            ("auditor@library.com", "Meera", "Nair", "EMP-105", "Auditor", "Auditor"),
        ]
        for email, fn, ln, code, desig, role in staff_specs:
            u, created = User.objects.get_or_create(
                email=email,
                defaults={"first_name": fn, "last_name": ln, "is_active": True},
            )
            if created:
                u.set_password("demo1234")
                u.save()
                StaffProfile.objects.create(
                    user=u,
                    employee_code=code,
                    designation=desig,
                    joined_on=timezone.localdate(),
                )
            u.groups.set([Group.objects.get(name=role)])

        # Seed 3 demo members if no members exist yet
        if Member.objects.count() == 0:
            s, _ = register_member(
                member_type=MemberType.STUDENT,
                full_name="Aarav Sharma",
                phone="9876500001",
                email="student@example.com",
                external_id="STU-2026-01",
                department="Computer Science",
                created_by=admin,
                create_portal_account=True,
                send_invite=False,
            )
            s.user.set_password("demo1234")
            s.user.must_change_password = False
            s.user.save()

            e, _ = register_member(
                member_type=MemberType.EMPLOYEE,
                full_name="Dr. Priya Verma",
                phone="9876500002",
                email="employee@example.com",
                external_id="FAC-104",
                department="Physics",
                created_by=admin,
                create_portal_account=True,
                send_invite=False,
            )
            e.user.set_password("demo1234")
            e.user.must_change_password = False
            e.user.save()

            o, _ = register_member(
                member_type=MemberType.OUTSIDER,
                full_name="Rohan Desai",
                phone="9876500003",
                email="outsider@example.com",
                id_proof_type="Aadhaar",
                id_proof_number="123456789012",
                plan_months=12,
                created_by=admin,
                create_portal_account=True,
                send_invite=False,
            )
            o.user.set_password("demo1234")
            o.user.must_change_password = False
            o.user.save()

        # Seed 15 books and 40 copies if catalog is empty
        if Book.objects.count() == 0:
            cats = {
                name: Category.objects.get_or_create(name=name)[0]
                for name in ("Computer Science", "Literature", "Science", "Reference")
            }
            book_specs = [
                ("Database Systems", "Abraham Silberschatz", "Computer Science", ItemType.TEXTBOOK, "650.00", 3),
                ("Operating System Concepts", "Abraham Silberschatz", "Computer Science", ItemType.TEXTBOOK, "700.00", 3),
                ("Introduction to Algorithms", "Thomas Cormen", "Computer Science", ItemType.TEXTBOOK, "850.00", 3),
                ("Clean Code", "Robert C. Martin", "Computer Science", ItemType.GENERAL, "550.00", 3),
                ("The Pragmatic Programmer", "David Thomas", "Computer Science", ItemType.GENERAL, "600.00", 3),
                ("Python Crash Course", "Eric Matthes", "Computer Science", ItemType.GENERAL, "500.00", 3),
                ("Two Years with Django", "Daniel Roy Greenfeld", "Computer Science", ItemType.GENERAL, "620.00", 3),
                ("A Brief History of Time", "Stephen Hawking", "Science", ItemType.GENERAL, "400.00", 3),
                ("Cosmos", "Carl Sagan", "Science", ItemType.GENERAL, "450.00", 3),
                ("Sapiens", "Yuval Noah Harari", "Literature", ItemType.GENERAL, "499.00", 3),
                ("To Kill a Mockingbird", "Harper Lee", "Literature", ItemType.GENERAL, "350.00", 3),
                ("1984", "George Orwell", "Literature", ItemType.GENERAL, "299.00", 3),
                ("Discrete Mathematics", "Kenneth Rosen", "Computer Science", ItemType.TEXTBOOK, "680.00", 2),
                ("Oxford English Dictionary", "Oxford Press", "Reference", ItemType.REFERENCE, "1500.00", 1),
                ("CRC Handbook of Physics", "CRC Press", "Reference", ItemType.REFERENCE, "2200.00", 1),
            ]
            for idx, (title, author_name, cat_name, item_type, price, qty) in enumerate(book_specs, start=1):
                author, _ = Author.objects.get_or_create(name=author_name)
                book = create_or_update_book(
                    title=title,
                    isbn=f"978000000{idx:04d}",
                    authors_list=[author],
                    category=cats[cat_name],
                    item_type=item_type,
                    price=Decimal(price),
                    actor=admin,
                )
                add_copies(
                    book=book,
                    quantity=qty,
                    shelf_location=f"R{(idx % 5) + 1}-S{idx}",
                    acquired_on=date(2026, 1, 15),
                    actor=admin,
                )

            # Seed 1 overdue loan for the student so return + fine demo works immediately
            student = Member.objects.filter(member_type=MemberType.STUDENT).first()
            first_copy = BookCopy.objects.filter(book__item_type=ItemType.GENERAL, status=BookCopy.Status.AVAILABLE).first()
            if student and first_copy and Loan.objects.count() == 0:
                issue_book(
                    member=student,
                    copy=first_copy,
                    issued_by=admin,
                    issue_date=timezone.localdate() - timedelta(days=20),
                )

        self.stdout.write(self.style.SUCCESS("Demo data seeded successfully (password: demo1234)."))
