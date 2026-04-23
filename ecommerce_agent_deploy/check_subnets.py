"""Query the deployed VPC subnet IDs from CloudFormation."""

import boto3

REGION = "us-east-1"
cf = boto3.client("cloudformation", region_name=REGION)
ec2 = boto3.client("ec2", region_name=REGION)

# Find the network stack
print("Looking for AgentCoreDemo network stack...")
stacks = cf.list_stacks(StackStatusFilter=["CREATE_COMPLETE", "UPDATE_COMPLETE"])
for s in stacks["StackSummaries"]:
    if "Network" in s["StackName"] and "AgentCore" in s["StackName"]:
        print(f"  Found: {s['StackName']}")

# Get VPC from the stack resources
stack_name = "AgentCoreDemoNetwork"
print(f"\nResources in {stack_name}:")
try:
    resources = cf.list_stack_resources(StackName=stack_name)
    vpc_id = None
    for r in resources["StackResourceSummaries"]:
        rt = r["ResourceType"]
        lid = r["LogicalResourceId"]
        pid = r.get("PhysicalResourceId", "")
        if "VPC" in rt or "Subnet" in rt:
            print(f"  {lid}: {rt} = {pid}")
            if rt == "AWS::EC2::VPC":
                vpc_id = pid

    if vpc_id:
        print(f"\nVPC ID: {vpc_id}")
        subnets = ec2.describe_subnets(
            Filters=[{"Name": "vpc-id", "Values": [vpc_id]}]
        )
        print("\nSubnets:")
        for sn in subnets["Subnets"]:
            sid = sn["SubnetId"]
            az = sn["AvailabilityZone"]
            cidr = sn["CidrBlock"]
            tags = {t["Key"]: t["Value"] for t in sn.get("Tags", [])}
            name = tags.get("Name", "")
            print(f"  {sid}  {az}  {cidr}  {name}")
except Exception as e:
    print(f"  Error: {e}")
