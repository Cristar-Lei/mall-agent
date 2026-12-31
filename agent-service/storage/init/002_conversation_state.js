// Immutable migration: server-side conversation organization and resumable turns.
const databaseName = process.env.AGENT_ARCHIVE_DATABASE || "my_mall_agent";
const target = db.getSiblingDB(databaseName);

target.runCommand({
  collMod: "conversations",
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
        title: { bsonType: ["string", "null"] },
        folder: { bsonType: ["string", "null"] },
        pinned_at: { bsonType: ["date", "null"] },
        archived_at: { bsonType: ["date", "null"] },
        next_seq: { bsonType: ["int", "long"], minimum: 0 },
        item_count: { bsonType: ["int", "long"], minimum: 0 },
        revision: { bsonType: ["int", "long"], minimum: 1 },
        created_at: { bsonType: "date" },
        updated_at: { bsonType: "date" },
      },
    },
  },
});

if (!target.getCollectionNames().includes("conversation_turns")) {
  target.createCollection("conversation_turns", {
    validator: {
      $jsonSchema: {
        bsonType: "object",
        required: [
          "_id",
          "conversation_id",
          "customer_id",
          "status",
          "question",
          "analysis",
          "answer",
          "products",
          "next_questions",
          "tool_calls",
          "error_detail",
          "created_at",
          "updated_at",
        ],
        properties: {
          _id: { bsonType: "string" },
          conversation_id: { bsonType: "string" },
          customer_id: { bsonType: "int" },
          status: {
            enum: [
              "pending",
              "streaming",
              "completed",
              "failed",
              "cancelled",
            ],
          },
          question: { bsonType: "string" },
          analysis: { bsonType: "string" },
          answer: { bsonType: "string" },
          products: { bsonType: "array" },
          next_questions: { bsonType: "array" },
          tool_calls: { bsonType: "array" },
          error_detail: { bsonType: ["string", "null"] },
          created_at: { bsonType: "date" },
          updated_at: { bsonType: "date" },
        },
      },
    },
  });
}

if (!target.getCollectionNames().includes("conversation_folders")) {
  target.createCollection("conversation_folders", {
    validator: {
      $jsonSchema: {
        bsonType: "object",
        required: [
          "_id",
          "customer_id",
          "name",
          "created_at",
          "updated_at",
        ],
        properties: {
          _id: { bsonType: "string" },
          customer_id: { bsonType: "int" },
          name: { bsonType: "string", maxLength: 100 },
          created_at: { bsonType: "date" },
          updated_at: { bsonType: "date" },
        },
      },
    },
  });
}

target.conversation_turns.createIndex(
  { conversation_id: 1, created_at: 1 },
  { name: "idx_turns_conversation_created" },
);
target.conversation_turns.createIndex(
  { status: 1, updated_at: 1 },
  { name: "idx_turns_status_updated" },
);
target.conversation_folders.createIndex(
  { customer_id: 1, name: 1 },
  { name: "uq_folders_customer_name", unique: true },
);
