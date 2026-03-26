"""Seed the database with 10 sample service requests."""

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.models import CategoryEnum, PriorityEnum, ServiceRequest, StatusEnum, StatusUpdate

logger = logging.getLogger(__name__)

SEED_DATA = [
    {
        "title": "Large pothole on Kerkstraat",
        "description": "There is a large pothole approximately 30cm deep on Kerkstraat near house number 42. Multiple cyclists have reported near-accidents.",
        "category": CategoryEnum.pothole,
        "status": StatusEnum.in_progress,
        "priority": PriorityEnum.high,
        "reporter_name": "Jan de Vries",
        "reporter_email": "jan.devries@example.nl",
        "location": "Kerkstraat 42, Amsterdam",
    },
    {
        "title": "Broken streetlight on Marktplein",
        "description": "The streetlight at the corner of Marktplein and Dorpsstraat has been flickering for two weeks and is now completely off. The area is very dark at night.",
        "category": CategoryEnum.streetlight,
        "status": StatusEnum.open,
        "priority": PriorityEnum.medium,
        "reporter_name": "Maria Jansen",
        "reporter_email": "m.jansen@example.nl",
        "location": "Marktplein 1, Utrecht",
    },
    {
        "title": "Overflowing waste bin at Vondelpark entrance",
        "description": "The large waste bin at the south entrance of Vondelpark has been overflowing since Saturday. Trash is blowing around the area.",
        "category": CategoryEnum.waste,
        "status": StatusEnum.resolved,
        "priority": PriorityEnum.medium,
        "reporter_name": "Pieter Bakker",
        "reporter_email": "p.bakker@example.nl",
        "location": "Vondelpark Zuid Ingang, Amsterdam",
    },
    {
        "title": "Damaged playground equipment in Wilhelminapark",
        "description": "The swing set in Wilhelminapark has a broken chain on the left swing. This is a safety hazard for children.",
        "category": CategoryEnum.park,
        "status": StatusEnum.open,
        "priority": PriorityEnum.urgent,
        "reporter_name": "Sophie van Dijk",
        "reporter_email": "sophie.vandijk@example.nl",
        "location": "Wilhelminapark, Den Haag",
    },
    {
        "title": "Cracked pavement on Fietspad Oost",
        "description": "A section of roughly 5 meters of the bicycle path has severe cracks and raised edges. Tree roots seem to be pushing up the pavement.",
        "category": CategoryEnum.pothole,
        "status": StatusEnum.open,
        "priority": PriorityEnum.medium,
        "reporter_name": "Kees Mulder",
        "reporter_email": "k.mulder@example.nl",
        "location": "Fietspad Oost, Eindhoven",
    },
    {
        "title": "Three streetlights out on Laan van Meerdervoort",
        "description": "Three consecutive streetlights (poles 145, 146, 147) on Laan van Meerdervoort between Statenlaan and Fahrenheitstraat are not working.",
        "category": CategoryEnum.streetlight,
        "status": StatusEnum.in_progress,
        "priority": PriorityEnum.high,
        "reporter_name": "Anna de Groot",
        "reporter_email": "a.degroot@example.nl",
        "location": "Laan van Meerdervoort 200, Den Haag",
    },
    {
        "title": "Illegal dumping near canal",
        "description": "Someone has dumped furniture and household items near the Singel canal bridge. There are mattresses, chairs, and bags of waste blocking part of the footpath.",
        "category": CategoryEnum.waste,
        "status": StatusEnum.open,
        "priority": PriorityEnum.high,
        "reporter_name": "Thomas Visser",
        "reporter_email": "t.visser@example.nl",
        "location": "Singel bij brug 34, Amsterdam",
    },
    {
        "title": "Fallen tree branch in Noorderplantsoen",
        "description": "A large branch has fallen from an old oak tree in Noorderplantsoen. It is partially blocking the main walking path and could be dangerous.",
        "category": CategoryEnum.park,
        "status": StatusEnum.closed,
        "priority": PriorityEnum.urgent,
        "reporter_name": "Lisa Smit",
        "reporter_email": "l.smit@example.nl",
        "location": "Noorderplantsoen, Groningen",
    },
    {
        "title": "Pothole on Stationsweg causing traffic issues",
        "description": "A growing pothole on Stationsweg near the train station is causing cars to swerve into the bicycle lane. Very dangerous during rush hour.",
        "category": CategoryEnum.pothole,
        "status": StatusEnum.in_progress,
        "priority": PriorityEnum.urgent,
        "reporter_name": "Willem Bos",
        "reporter_email": "w.bos@example.nl",
        "location": "Stationsweg 15, Rotterdam",
    },
    {
        "title": "Request for additional waste bins on Strandweg",
        "description": "During summer months the existing waste bins on Strandweg are always full by noon. We request additional bins to be placed along the beach promenade.",
        "category": CategoryEnum.other,
        "status": StatusEnum.open,
        "priority": PriorityEnum.low,
        "reporter_name": "Eva Hendriks",
        "reporter_email": "e.hendriks@example.nl",
        "location": "Strandweg, Scheveningen",
    },
]


async def seed_database() -> None:
    """Insert seed data if the table is empty."""
    async with async_session() as session:
        # Check if data already exists
        result = await session.execute(select(ServiceRequest.id).limit(1))
        if result.scalar_one_or_none() is not None:
            logger.info("Database already seeded, skipping")
            return

        now = datetime.now(timezone.utc)

        for i, data in enumerate(SEED_DATA):
            created_at = now - timedelta(days=30 - i * 3, hours=i * 2)
            request_obj = ServiceRequest(
                **data,
                created_at=created_at,
                updated_at=created_at,
            )

            # Set resolved_at for resolved/closed requests
            if data["status"] in (StatusEnum.resolved, StatusEnum.closed):
                request_obj.resolved_at = created_at + timedelta(days=2, hours=5)
                request_obj.updated_at = request_obj.resolved_at

            session.add(request_obj)
            await session.flush()

            # Create status updates for non-open requests
            if data["status"] != StatusEnum.open:
                # Open -> current status
                transitions = []
                if data["status"] == StatusEnum.in_progress:
                    transitions = [(StatusEnum.open, StatusEnum.in_progress, "Assigned to maintenance team")]
                elif data["status"] == StatusEnum.resolved:
                    transitions = [
                        (StatusEnum.open, StatusEnum.in_progress, "Assigned to maintenance team"),
                        (StatusEnum.in_progress, StatusEnum.resolved, "Issue has been fixed"),
                    ]
                elif data["status"] == StatusEnum.closed:
                    transitions = [
                        (StatusEnum.open, StatusEnum.in_progress, "Assigned to maintenance team"),
                        (StatusEnum.in_progress, StatusEnum.resolved, "Issue has been fixed"),
                        (StatusEnum.resolved, StatusEnum.closed, "Verified and closed by inspector"),
                    ]

                for j, (old_s, new_s, comment) in enumerate(transitions):
                    update = StatusUpdate(
                        request_id=request_obj.id,
                        old_status=old_s,
                        new_status=new_s,
                        comment=comment,
                        created_at=created_at + timedelta(days=j + 1),
                    )
                    session.add(update)

        await session.commit()
        logger.info("Seeded database with %d service requests", len(SEED_DATA))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(seed_database())
