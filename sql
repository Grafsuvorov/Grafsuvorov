CREATE TABLE rls.rls_bi_roles (
	"role" varchar NOT NULL,
	unit_id varchar NULL,
	rls_type varchar NULL,
	dt_created date DEFAULT now() NULL,
	source_system varchar DEFAULT '0'::character varying NOT NULL
)
DISTRIBUTED BY ("role");
BI_F702	F702	user_to_plant_code	2026-01-29	SAP
BI_Metallcom	F307	user_to_plant_code	2026-06-17	SAP
BI_Metallcom	F124	user_to_plant_code	2026-06-17	SAP
BI_Metallcom	F977	user_to_plant_code	2026-06-17	SAP
BI_Metallcom	F307	user_to_unit_balance_code	2026-06-18	SAP


CREATE TABLE rls.rls_bi_pbe_roles (
	"role" varchar NOT NULL,
	unit_id varchar NULL,
	rls_type varchar NULL,
	dt_created date DEFAULT now() NULL,
	source_system varchar DEFAULT '0'::character varying NOT NULL
)
DISTRIBUTED BY ("role");

BI_PBE_101000C	101000C	user_to_pbe_code	2026-12-04	BW
BI_PBE_105000A	105000A	user_to_pbe_code	2026-12-04	BW
BI_PBE_105000M	105000M	user_to_pbe_code	2026-12-04	BW

CREATE TABLE rls.rls_bi_pbe_users (
	ad_user varchar(500) NULL,
	"role" varchar(500) NULL,
	role_descr varchar(500) NULL,
	"timestamp" date NULL,
	is_deleted bool DEFAULT false NULL
)
DISTRIBUTED BY (ad_user);

marchukkv	BI_PBE_101000A	DWH-18630	2026-12-07	false
marchukkv	BI_PBE_101000C	DWH-18630	2026-12-07	false

