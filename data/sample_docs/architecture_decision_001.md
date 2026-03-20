# ADR 001: Switching from RabbitMQ to Kafka
Date: 2023-08-15
Author: Alex Chen, Staff Engineer (Payments Team)

Context:
Our core transaction pipeline currently handles 10,000 messages per second using RabbitMQ. However, during Black Friday load testing, RabbitMQ began dropping messages and struggling with horizontal scaling across our multi-region setup. 

Decision:
We are migrating the transaction pipeline to Apache Kafka. Kafka's distributed log architecture allows us to scale horizontally much easier. It also gives us message replayability, which will be crucial for the new Data Science auditing requirements coming in Q4.

Consequences:
The Payments team will need to rewrite the consumer microservices in Go. The Infrastructure team will provision the new Kafka clusters using Strimzi on Kubernetes.
