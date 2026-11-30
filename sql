login as: root
root@10.66.129.242's password:
Last login: Fri Nov 27 15:57:31 2026 from rgm-wd-c1468zqs.hq.root.ad
###############################################################################
###  С ДАННОГО СЕРВЕРА НЕОБХОДИМО ПЕРЕНЕСТИ ВСЕ НУЖНЫЕ ПРИЛОЖЕНИЯ/СЕРВИСЫ   ###
###            НА НОВЫЙ СЕРВЕР rgm-t-dwhapp01.hq.root.ad                    ###
###                     ЭТОТ СЕРВЕР БУДЕТ УДАЛЁН !!!                        ###
###############################################################################
[root@rgm-s-dwhapp01 ~]# cd ..
[root@rgm-s-dwhapp01 /]# cd root/
[root@rgm-s-dwhapp01 ~]# cd table-dependency-viewer
[root@rgm-s-dwhapp01 table-dependency-viewer]# df -h
Filesystem                Size  Used Avail Use% Mounted on
devtmpfs                   24G     0   24G   0% /dev
tmpfs                      24G  8.0K   24G   1% /dev/shm
tmpfs                      24G  2.5G   22G  11% /run
tmpfs                      24G     0   24G   0% /sys/fs/cgroup
/dev/mapper/centos-root    44G   44G   20K 100% /
/dev/sda1                1014M  182M  833M  18% /boot
/dev/mapper/vg01-lvmdata   99G   99G     0 100% /u01
tmpfs                     4.7G  4.0K  4.7G   1% /run/user/0
overlay                    99G   99G     0 100% /u01/docker-volumes/overlay2/c3ead836d07f4521b46bed8084218e0e4d539c61e37165c58b6876d8f7e0cafb/merged
overlay                    99G   99G     0 100% /u01/docker-volumes/overlay2/672e934ce32b65fc0a0c2765651cbcd20e52f5017e59ab49c9d2b2db8f6e6ebe/merged
overlay                    99G   99G     0 100% /u01/docker-volumes/overlay2/40d4a390c264fc235146dcb6f3169785679b4f0a53efeb43f36b2d410c5e460e/merged
overlay                    99G   99G     0 100% /u01/docker-volumes/overlay2/15429e97635b54feed1f7dd3fd7b486282e5f020bcef5f0f2cb9a61571b70c81/merged
tmpfs                     4.7G     0  4.7G   0% /run/user/1020
overlay                    99G   99G     0 100% /u01/docker-volumes/overlay2/6fffb374b64c071ef89cdbe16ff24672ce2ee8018ff69b2df5fff8eb8784b9ce/merged
overlay                    99G   99G     0 100% /u01/docker-volumes/overlay2/e940b2c0a8e5c35a2b659ef3e209a1a23a7b0c667d52666491b0992e7b338402/merged
overlay                    99G   99G     0 100% /u01/docker-volumes/overlay2/dfc2563a66387786983f42e53d7c829b37cb4d437ad279f94d414ad1ec2a5589/merged
overlay                    99G   99G     0 100% /u01/docker-volumes/overlay2/5fc417f8db5416f65652924ba0dcb3a9e65846a05632147730625584a0bc99ed/merged
overlay                    99G   99G     0 100% /u01/docker-volumes/overlay2/feb8a91a491ef7690d58fe21f8b0c3ed45525baed55f834677d19383e5530cf8/merged
overlay                    99G   99G     0 100% /u01/docker-volumes/overlay2/c73ec9a9ffa761662314f60a714f82b6d57d5af9d4886a7f789d6a0d06e5743c/merged
[root@rgm-s-dwhapp01 table-dependency-viewer]# df -i
Filesystem                Inodes   IUsed   IFree IUse% Mounted on
devtmpfs                 6156472     432 6156040    1% /dev
tmpfs                    6159460       3 6159457    1% /dev/shm
tmpfs                    6159460    2338 6157122    1% /run
tmpfs                    6159460      16 6159444    1% /sys/fs/cgroup
/dev/mapper/centos-root  1239912 1239670     242  100% /
/dev/sda1                 524288     333  523955    1% /boot
/dev/mapper/vg01-lvmdata 6553600 3240976 3312624   50% /u01
tmpfs                    6159460       3 6159457    1% /run/user/0
overlay                  6553600 3240976 3312624   50% /u01/docker-volumes/overlay2/c3ead836d07f4521b46bed8084218e0e4d539c61e37165c58b6876d8f7e0cafb/merged
overlay                  6553600 3240976 3312624   50% /u01/docker-volumes/overlay2/672e934ce32b65fc0a0c2765651cbcd20e52f5017e59ab49c9d2b2db8f6e6ebe/merged
overlay                  6553600 3240976 3312624   50% /u01/docker-volumes/overlay2/40d4a390c264fc235146dcb6f3169785679b4f0a53efeb43f36b2d410c5e460e/merged
overlay                  6553600 3240976 3312624   50% /u01/docker-volumes/overlay2/15429e97635b54feed1f7dd3fd7b486282e5f020bcef5f0f2cb9a61571b70c81/merged
tmpfs                    6159460       1 6159459    1% /run/user/1020
overlay                  6553600 3240976 3312624   50% /u01/docker-volumes/overlay2/6fffb374b64c071ef89cdbe16ff24672ce2ee8018ff69b2df5fff8eb8784b9ce/merged
overlay                  6553600 3240976 3312624   50% /u01/docker-volumes/overlay2/e940b2c0a8e5c35a2b659ef3e209a1a23a7b0c667d52666491b0992e7b338402/merged
overlay                  6553600 3240976 3312624   50% /u01/docker-volumes/overlay2/dfc2563a66387786983f42e53d7c829b37cb4d437ad279f94d414ad1ec2a5589/merged
overlay                  6553600 3240976 3312624   50% /u01/docker-volumes/overlay2/5fc417f8db5416f65652924ba0dcb3a9e65846a05632147730625584a0bc99ed/merged
overlay                  6553600 3240976 3312624   50% /u01/docker-volumes/overlay2/feb8a91a491ef7690d58fe21f8b0c3ed45525baed55f834677d19383e5530cf8/merged
overlay                  6553600 3240976 3312624   50% /u01/docker-volumes/overlay2/c73ec9a9ffa761662314f60a714f82b6d57d5af9d4886a7f789d6a0d06e5743c/merged
[root@rgm-s-dwhapp01 table-dependency-viewer]# docker system df
TYPE            TOTAL     ACTIVE    SIZE      RECLAIMABLE
Images          254       10        57.56GB   47.18GB (81%)
Containers      10        10        7.333GB   0B (0%)
Local Volumes   14        1         11.37GB   608.5MB (5%)
Build Cache     617       0         5.115GB   5.115GB
[root@rgm-s-dwhapp01 table-dependency-viewer]# docker compose exec api sh -c 'df -h /tmp; df -i /tmp; du -sh /tmp'
failed to create runc console socket: mkdir /tmp/pty3861014053: no space left on device: unknown
