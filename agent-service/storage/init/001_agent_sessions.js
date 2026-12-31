// Immutable first migration for Agent conversation archives.
const databaseName = process.env.AGENT_ARCHIVE_DATABASE || "my_mall_agent";
const target = db.getSiblingDB(databaseName);
const existing = target.getCollectionNames();

if (!existing.includes("conversations")) {
  target.createCollection("conversations", {
    validator: {
      $jsonSchema: {
        bsonType: "object",
        required: [
          "_id",
          "customer_id",
          "agent",
          "provider",
          "model",
          "status",
          "next_seq",
          "item_count",
          "revision",
          "created_at",
          "updated_at",
        ],
        properties: {
          _id: { bsonType: "string" },
          customer_id: { bsonType: "int" },
          agent: { bsonType: "string" },
          provider: { bsonType: "string" },
          model: { bsonType: "string" },
          status: { enum: ["active"] },
          next_seq: { bsonType: ["int", "long"], minimum: 0 },
          item_count: { bsonType: ["int", "long"], minimum: 0 },
          revision: { bsonType: ["int", "long"], minimum: 1 },
          created_at: { bsonType: "date" },
          updated_at: { bsonType: "date" },
        },
      },
    },
  });
}

if (!existing.includes("conversation_items")) {
  target.createCollection("conversation_items", {
    validator: {
      $jsonSchema: {
        bsonType: "object",
        required: [
          "_id",
          "conversation_id",
          "seq",
          "item_type",
          "payload_json",
          "created_at",
        ],
        properties: {
          _id: { bsonType: "string" },
          conversation_id: { bsonType: "string" },
          seq: { bsonType: ["int", "long"], minimum: 0 },
          item_type: { bsonType: "string" },
          payload_json: { bsonType: "string" },
          created_at: { bsonType: "date" },
        },
      },
    },
  });
}

target.conversations.createIndex(
  { customer_id: 1, updated_at: -1 },
  { name: "idx_conversations_customer_updated" },
);
target.conversations.createIndex(
  { updated_at: -1 },
  { name: "idx_conversations_updated" },
);
target.conversation_items.createIndex(
  { conversation_id: 1, seq: 1 },
  { name: "uq_items_conversation_seq", unique: true },
);
target.conversation_items.createIndex(
  { created_at: 1 },
  { name: "idx_items_created" },
);
