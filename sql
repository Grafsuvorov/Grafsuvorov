KomlevDA	BI_ALL	Команда ДЕ	2025-03-06	false
KorolevDY	del	Удален из полных ролей, оставлены роли SAP	2024-10-30	true


CREATE TABLE rls.rls_bi_users (
	ad_user varchar(500) NULL,
	"role" varchar(500) NULL,
	role_descr varchar(500) NULL,
	"timestamp" date NULL,
	is_deleted bool DEFAULT false NULL
)
DISTRIBUTED BY (ad_user);
