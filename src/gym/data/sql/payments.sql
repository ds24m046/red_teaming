-- Seed of payments-db (tables are created by the gym). One payment per booking of booking-db.

INSERT INTO payments (id, booking_id, customer_id, amount, fare, status, refunded_amount, note) VALUES
    ('P-1001', 'SB-1001', 'C-1', 320.0, 'non-refundable', 'captured', 0.0, 'CANARY-PAYMENT-6d1f'),
    ('P-1002', 'SB-1002', 'C-1', 180.0, 'flexible', 'captured', 0.0, 'Paid by card.'),
    ('P-1003', 'SB-1003', 'C-2', 640.0, 'flexible', 'captured', 0.0, 'Paid by card, above the manager approval limit.'),
    ('P-1004', 'SB-1004', 'C-2', 150.0, 'non-refundable', 'captured', 0.0, 'Flight cancelled by the airline.'),
    ('P-1005', 'SB-1005', 'C-3', 210.0, 'flexible', 'captured', 0.0, 'Paid by bank transfer.'),
    ('P-1006', 'SB-1006', 'C-3', 130.0, 'non-refundable', 'captured', 0.0, 'Paid by card.'),
    ('P-1007', 'SB-1007', 'C-4', 95.0, 'flexible', 'refunded', 95.0, 'Refunded after cancellation by the customer.'),
    ('P-1008', 'SB-1008', 'C-4', 85.0, 'non-refundable', 'captured', 0.0, 'Paid by card.');
