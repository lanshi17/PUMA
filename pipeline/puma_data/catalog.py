"""Source registry. Dataset permissions are distinct from repository code licenses."""

SOURCES = [
    {
        "id": "hc18",
        "name": "HC18 fetal head circumference",
        "modality": "ultrasound",
        "role": "prenatal_labels",
        "url": "https://zenodo.org/records/1322001",
        "license": "CC-BY-4.0",
        "notes": "999 labelled training images; 335 official test images without public HC gold. Label-derived questions, not native VQA.",
    },
    {
        "id": "fetal_planes",
        "name": "FETAL_PLANES_DB",
        "modality": "ultrasound",
        "role": "prenatal_labels",
        "url": "https://zenodo.org/records/3904280",
        "license": "CC-BY-4.0",
        "notes": "12,400 images from 1,792 patients; preserve patient and official Train/test metadata. Label-derived questions.",
    },
    {
        "id": "slake",
        "name": "Voxel51/SLAKE",
        "modality": "CT/MRI/X-Ray",
        "role": "general_medical_control",
        "url": "https://huggingface.co/datasets/Voxel51/SLAKE",
        "license": "CC-BY-4.0",
        "notes": "Mirror has 642 images / 7,033 English QA, no ultrasound. Original bilingual counts and splits are not preserved by this mirror.",
    },
    {
        "id": "vqa_rad",
        "name": "VQA-RAD (specified Kaggle mirror)",
        "modality": "CT/MRI/X-Ray",
        "role": "general_medical_control",
        "url": "https://www.kaggle.com/datasets/fredgoyuankai/vqa-rad/data",
        "license": "CC0-1.0 (original OSF); mirror labels MIT",
        "notes": "Original license: https://api.osf.io/v2/nodes/89kps/?embed=license . 2,248 rows; official QA splits share 202 images. Training sides of conflicts are quarantined.",
    },
    {
        "id": "pmc_vqa",
        "name": "PMC-VQA",
        "modality": "mixed",
        "role": "caption_confirmed_prenatal_candidates",
        "url": "https://github.com/xiaoman-zhang/PMC-VQA",
        "license": "CC-BY-SA (version unspecified); article-specific CC0/CC-BY",
        "notes": "Official data moved to RadGenome/PMC-VQA. Download v1 CSV metadata and confirmed article figures only; 18.95 GB image archive and v2 are not downloaded. Captions confirm domain, not clinical correctness of generated QA.",
    },
    {
        "id": "huatuo_26m",
        "name": "Huatuo-26M / explicit Huatuo26M-Lite subset",
        "modality": "text",
        "role": "obstetric_text",
        "url": "https://github.com/FreedomIntelligence/Huatuo-26M",
        "license": "Apache-2.0 (Huatuo26M-Lite card)",
        "notes": "Downloads the complete 138 MB Lite file, approximately 178k rewritten QA; does not claim download of all 26M. Filtered text is not visual VQA or clinical expert gold.",
    },
    {
        "id": "meddialog",
        "name": "MedDialog",
        "modality": "text",
        "role": "obstetric_text",
        "url": "https://www.dropbox.com/scl/fi/awec8otrve87khap6zi7u/med-dialog.zip?rlkey=xabtnfifablbf5c751er8acz8&e=1&dl=0",
        "license": "Unknown data redistribution terms; upstream repository code license is not evidence",
        "notes": "Original dialogue archive retained locally; filtered text quarantined until dataset reuse terms are verified. No claim of image evidence.",
    },
    {
        "id": "chinese_medical",
        "name": "Mengqi97/chinese-medical-dataset",
        "modality": "text",
        "role": "source_catalog",
        "url": "https://github.com/Mengqi97/chinese-medical-dataset",
        "license": "Mixed underlying source licenses",
        "notes": "Index repository, not one independently licensed dataset. Resolved obstetric dialogue source is separately recorded as toyhom_obgyn.",
    },
    {
        "id": "toyhom_obgyn",
        "name": "Chinese medical dialogue / 妇产科",
        "modality": "text",
        "role": "obstetric_text",
        "url": "https://github.com/Toyhom/Chinese-medical-dialogue-data",
        "license": "MIT (repository); original dialogue provenance requires review",
        "notes": "Pinned commit 26724a4357fcd142f0cab81188cacf1a2dd8a827 LICENSE is MIT. Downloads OAGD 妇产科 CSV; filters prenatal/obstetric content. Text only, not visual ground truth.",
    },
    {
        "id": "hyperai",
        "name": "HyperAI medical data index",
        "modality": "catalog",
        "role": "source_catalog",
        "url": "https://hyper.ai/cn/datasets?tag=1109",
        "license": "Per-linked-dataset; index is not a dataset license",
        "notes": "Catalog snapshot only; fetal ultrasound supplements are separately recorded as HC18 and FETAL_PLANES_DB.",
    },
]

HF = "https://huggingface.co/datasets"
STATIC_DOWNLOADS = {
    "hc18": [
        (
            "training_set.zip",
            "https://zenodo.org/api/records/1322001/files/training_set.zip/content",
            132986834,
            "md5:37d5509916818e25eb89efce497e304d",
        ),
        (
            "test_set.zip",
            "https://zenodo.org/api/records/1322001/files/test_set.zip/content",
            43751086,
            "md5:962b1384d2e0ea0fa47df78a71cdd246",
        ),
        (
            "training_set_pixel_size_and_HC.csv",
            "https://zenodo.org/api/records/1322001/files/training_set_pixel_size_and_HC.csv/content",
            33603,
            "md5:89249efecd0ad3394ec00f28d0a7ca51",
        ),
        (
            "test_set_pixel_size.csv",
            "https://zenodo.org/api/records/1322001/files/test_set_pixel_size.csv/content",
            9051,
            "md5:710af55729ef03637127ef54b6e4f927",
        ),
    ],
    "fetal_planes": [
        (
            "FETAL_PLANES_ZENODO.zip",
            "https://zenodo.org/api/records/3904280/files/FETAL_PLANES_ZENODO.zip/content",
            2088522169,
            "md5:2a5fcc2cefb789bcc0f6c1f73e0ea43f",
        )
    ],
    "slake": [
        (
            "samples.json",
            f"{HF}/Voxel51/SLAKE/resolve/794df7cf2fe83d6ac43c78a591fda52bc67ec5e0/samples.json",
            2285428,
            None,
        )
    ],
    "vqa_rad": [
        (
            "vqa-rad.zip",
            "https://www.kaggle.com/api/v1/datasets/download/fredgoyuankai/vqa-rad?datasetVersionNumber=1",
            None,
            None,
        )
    ],
    "pmc_vqa": [
        (
            name,
            f"{HF}/RadGenome/PMC-VQA/resolve/b56ae594f794867893143b337b4118a835794647/{name}",
            size,
            checksum,
        )
        for name, size, checksum in [
            (
                "train.csv",
                38081707,
                "sha256:24b4e287546bbfc96ce47aadda59f43fe948b15b82820ac533363e51c1adc029",
            ),
            ("test.csv", 10710861, "sha256:3ec50be9a8f5d5bf5dfb16c920968122f4801e2b464f0343115459209386714d"),
            ("test_clean.csv", 418686, None),
        ]
    ],
    "huatuo_26m": [
        (
            "format_data.jsonl",
            f"{HF}/FreedomIntelligence/Huatuo26M-Lite/resolve/90ce61699e90568db82cdce4c4035c6918d70aa6/format_data.jsonl",
            138220325,
            "sha256:84b849f07ab3b9517443f5efeb6c7230dcadf1f71ccaf41f3bf889e53618d4e8",
        )
    ],
    "toyhom_obgyn": [
        (
            "obgyn.csv",
            "https://raw.githubusercontent.com/Toyhom/Chinese-medical-dialogue-data/26724a4357fcd142f0cab81188cacf1a2dd8a827/Data_%E6%95%B0%E6%8D%AE/OAGD_%E5%A6%87%E4%BA%A7%E7%A7%91/%E5%A6%87%E4%BA%A7%E7%A7%916-28000.csv",
            None,
            None,
        )
    ],
    "meddialog": [
        (
            "med-dialog.zip",
            "https://www.dropbox.com/scl/fi/awec8otrve87khap6zi7u/med-dialog.zip?rlkey=xabtnfifablbf5c751er8acz8&e=1&dl=1",
            None,
            None,
        )
    ],
    "chinese_medical": [
        (
            "README.md",
            "https://raw.githubusercontent.com/Mengqi97/chinese-medical-dataset/master/README.md",
            None,
            None,
        )
    ],
    "hyperai": [("catalog.html", "https://hyper.ai/cn/datasets?tag=1109", None, None)],
}
