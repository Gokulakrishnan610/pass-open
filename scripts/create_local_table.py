"""Create the PassOpen table in LocalStack DynamoDB (same schema as template.yaml)."""
import boto3

ddb = boto3.client("dynamodb")
if "PassOpen" not in ddb.list_tables()["TableNames"]:
    ddb.create_table(
        TableName="PassOpen",
        AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}, {"AttributeName": "sk", "AttributeType": "S"}],
        KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
        BillingMode="PAY_PER_REQUEST",
    )
print(ddb.list_tables()["TableNames"])
