// A fixed batch of input records the ingest job processes.
export interface Rec {
  id: number;
  name?: string;
  price?: number;
}

export const RECORDS: Rec[] = [
  { id: 100101, name: "alpha", price: 9.99 },
  { id: 100102, name: "bravo" },
  { id: 100103, name: "charlie", price: 4.5 },
  { id: 100104, name: "delta" },
  { id: 100105, name: "echo", price: 12.0 },
];
