"""Single-table DynamoDB store.

Keys:
  pk = "<mode>#ROUTE#manali-sissu"   sk = "CLOSURE#<iso>#<id>"  official updates
                                     sk = "REPORT#<iso>#<id>"   scout reports
                                     sk = "FORECAST"             latest snowfall forecast
                                     sk = "TRIP#<id>"            trips being watched
  pk = "<mode>#SCOUTS"               sk = "<scout name>"         points and badges

<mode> is "live" or "demo", so the replayable demo day never mixes with real data.
Each item keeps its payload as JSON in "data", so no Decimal juggling is needed.
"""

import json
import os
import uuid
from datetime import datetime

from .route import ROUTE_ID

TABLE_NAME = os.environ.get("TABLE_NAME", "PassOpen")


def new_id() -> str:
    return uuid.uuid4().hex[:10]


class Store:
    def __init__(self, table=None):
        if table is None:
            import boto3

            table = boto3.resource("dynamodb").Table(TABLE_NAME)
        self.table = table

    # -- low level -------------------------------------------------------
    def _put(self, pk: str, sk: str, data: dict) -> dict:
        self.table.put_item(Item={"pk": pk, "sk": sk, "data": json.dumps(data, ensure_ascii=False)})
        return data

    def _get(self, pk: str, sk: str) -> dict | None:
        item = self.table.get_item(Key={"pk": pk, "sk": sk}).get("Item")
        return json.loads(item["data"]) if item else None

    def _query(self, pk: str, prefix: str = "") -> list[dict]:
        from boto3.dynamodb.conditions import Key

        cond = Key("pk").eq(pk)
        if prefix:
            cond = cond & Key("sk").begins_with(prefix)
        items, kwargs = [], {"KeyConditionExpression": cond}
        while True:
            page = self.table.query(**kwargs)
            items += [json.loads(i["data"]) for i in page.get("Items", [])]
            if "LastEvaluatedKey" not in page:
                return items
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def _delete_all(self, pk: str) -> None:
        from boto3.dynamodb.conditions import Key

        page = self.table.query(KeyConditionExpression=Key("pk").eq(pk), ProjectionExpression="pk, sk")
        with self.table.batch_writer() as batch:
            for i in page.get("Items", []):
                batch.delete_item(Key={"pk": i["pk"], "sk": i["sk"]})

    @staticmethod
    def _route(mode: str) -> str:
        return f"{mode}#ROUTE#{ROUTE_ID}"

    # -- official updates ------------------------------------------------
    def add_closure(self, mode: str, closure: dict) -> dict:
        closure.setdefault("id", new_id())
        return self._put(self._route(mode), f"CLOSURE#{closure['posted_at']}#{closure['id']}", closure)

    def closures(self, mode: str) -> list[dict]:
        return self._query(self._route(mode), "CLOSURE#")

    # -- scout reports ---------------------------------------------------
    def add_report(self, mode: str, report: dict) -> dict:
        report.setdefault("id", new_id())
        return self._put(self._route(mode), f"REPORT#{report['at']}#{report['id']}", report)

    def reports(self, mode: str) -> list[dict]:
        return self._query(self._route(mode), "REPORT#")

    # -- forecast --------------------------------------------------------
    def set_forecast(self, mode: str, forecast: dict) -> dict:
        return self._put(self._route(mode), "FORECAST", forecast)

    def forecast(self, mode: str) -> dict | None:
        return self._get(self._route(mode), "FORECAST")

    # -- trips -----------------------------------------------------------
    def put_trip(self, mode: str, trip: dict) -> dict:
        trip.setdefault("id", new_id())
        return self._put(self._route(mode), f"TRIP#{trip['id']}", trip)

    def trip(self, mode: str, trip_id: str) -> dict | None:
        return self._get(self._route(mode), f"TRIP#{trip_id}")

    # -- scouts ----------------------------------------------------------
    def scout(self, mode: str, name: str) -> dict:
        return self._get(f"{mode}#SCOUTS", name) or {"name": name, "points": 0, "badges": [], "reports": 0}

    def put_scout(self, mode: str, scout: dict) -> dict:
        return self._put(f"{mode}#SCOUTS", scout["name"], scout)

    def scouts(self, mode: str) -> list[dict]:
        return self._query(f"{mode}#SCOUTS")

    # -- demo reset ------------------------------------------------------
    def reset(self, mode: str) -> None:
        self._delete_all(self._route(mode))
        self._delete_all(f"{mode}#SCOUTS")


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="minutes")
