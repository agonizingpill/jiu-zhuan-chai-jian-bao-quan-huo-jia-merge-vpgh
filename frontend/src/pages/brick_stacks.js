        import {workspace} from '../workspace.js';
        import {el} from '../dom.js';

        const page = {
  "title": "返潮复测与孔形",
  "navTitle": "返潮复测与孔形（堆场掉签认领）",
  "module": "堆场砖垛实测与掉签认领",
  "caption": "砖垛孔形实测",
  "detail": "掉了来源签的砖垛先登记垛号、砖长、孔隙比和砖数并放入待认领堆；来源分类只作识别，分不清或首选凭单未放行时留堆，复核员找回原签后才能入账。",
  "path": "/brick_stacks",
  "summaryPath": "/brick_stacks/pending-pile",
  "columns": [
    {
      "name": "code",
      "label": "垛号"
    },
    {
      "name": "origin",
      "label": "拆建凭单"
    },
    {
      "name": "claim_status_label",
      "label": "认领/入账状态"
    },
    {
      "name": "length",
      "label": "单砖长 mm"
    },
    {
      "name": "perforation",
      "label": "孔隙比"
    },
    {
      "name": "wet",
      "label": "含湿率 %"
    },
    {
      "name": "weighed",
      "label": "水分复检"
    },
    {
      "name": "pieces",
      "label": "砖数"
    },
    {
      "name": "receipt_code",
      "label": "入账回执"
    },
    {
      "name": "merged",
      "label": "已合垛"
    }
  ],
  "layout": "stack",
  "view": "table",
  "actions": [
    {
      "name": "register_lost_stack",
      "label": "掉签登记并放入待认领堆",
      "path": "/brick_stacks/register-lost",
      "fields": [
        {
          "name": "code",
          "label": "砖垛号",
          "kind": "text",
          "initial": "BR-LOST"
        },
        {
          "name": "length",
          "label": "砖长 mm",
          "kind": "float",
          "initial": 194
        },
        {
          "name": "perforation",
          "label": "孔隙比",
          "kind": "float",
          "initial": 0.17
        },
        {
          "name": "pieces",
          "label": "砖数",
          "kind": "int",
          "initial": 32
        }
      ],
      "help": "只登记垛号、实测值和砖数；不填来源，登记后停留在待认领堆。",
      "roles": [
        "operator",
        "reviewer"
      ],
      "success": "已放入待认领堆"
    },
    {
      "name": "suggest_origin",
      "label": "用原签垛训练来源分类",
      "path": "/brick_stacks/suggest-origin",
      "fields": [
        {
          "name": "stack",
          "label": "砖垛号",
          "kind": "text",
          "initial": "BR-LOST"
        }
      ],
      "help": "按砖长和孔隙比识别首选来源；已撤销放行的凭单也参与训练，但不会自动递补次选。",
      "roles": [
        "operator",
        "reviewer"
      ],
      "success": "已给出来源识别结果"
    },
    {
      "name": "recover_tag",
      "label": "复核员找回原签",
      "path": "/brick_stacks/recover-tag",
      "fields": [
        {
          "name": "stack",
          "label": "砖垛号",
          "kind": "text",
          "initial": "BR-LOST"
        },
        {
          "name": "origin",
          "label": "原签凭单号",
          "kind": "text",
          "initial": "DEMO-K"
        }
      ],
      "help": "只有复核员可登记找回的原签；若凭单已撤销放行，仍不能入账。",
      "roles": [
        "reviewer"
      ],
      "success": "原签已找回"
    },
    {
      "name": "post_receipt",
      "label": "入账并取回原回执",
      "path": "/brick_stacks/post-receipt",
      "fields": [
        {
          "name": "stack",
          "label": "砖垛号",
          "kind": "text",
          "initial": "BR-LOST"
        },
        {
          "name": "origin",
          "label": "原签凭单号（已找回可留空）",
          "kind": "text",
          "initial": "DEMO-K",
          "required": false
        },
        {
          "name": "idempotency_key",
          "label": "幂等键（重试可留空）",
          "kind": "text",
          "initial": "",
          "required": false
        }
      ],
      "help": "与撤销放行并发时以凭单行锁后的状态为准；撤销先成就留堆。失败不减少待认领砖数，重试不重复计数，已入账返回原回执。",
      "roles": [
        "reviewer"
      ],
      "success": "已入账"
    },
    {
      "name": "survey_stack",
      "label": "登记孔形取样垛",
      "path": "/brick_stacks/survey-stack",
      "fields": [
        {
          "name": "code",
          "label": "砖垛号",
          "kind": "text",
          "initial": "BR-X"
        },
        {
          "name": "origin",
          "label": "单据",
          "kind": "text",
          "initial": "DEMO-K"
        },
        {
          "name": "length",
          "label": "砖长 mm",
          "kind": "float",
          "initial": 194
        },
        {
          "name": "perforation",
          "label": "孔隙比",
          "kind": "float",
          "initial": 0.17
        },
        {
          "name": "wet",
          "label": "含湿率 %",
          "kind": "float",
          "initial": 9
        },
        {
          "name": "pieces",
          "label": "砖数",
          "kind": "int",
          "initial": 32
        }
      ],
      "help": "有原签时登记砖长、孔隙与湿度；掉签请使用上方专用登记。",
      "roles": [
        "operator",
        "reviewer"
      ],
      "success": "已写入"
    },
    {
      "name": "confirm_moisture",
      "label": "复测返潮水平",
      "path": "/brick_stacks/confirm-moisture",
      "fields": [
        {
          "name": "stack",
          "label": "砖垛号",
          "initial": "BR-X",
          "kind": "text"
        },
        {
          "name": "wet",
          "label": "含湿率 %",
          "kind": "float",
          "initial": 3.6
        }
      ],
      "help": "复核湿度后保留读数。",
      "roles": [
        "reviewer"
      ],
      "success": "已写入"
    }
  ]
};

        export const {title} = page;
        export const key = "brick_stacks";
        export async function render(root, role) {
          await workspace(root, role, page);

        }
